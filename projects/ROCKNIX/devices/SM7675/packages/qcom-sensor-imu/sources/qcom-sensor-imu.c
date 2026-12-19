// SPDX-License-Identifier: GPL-2.0
// Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

/*
 * Streams the accelerometer and gyroscope of a Qualcomm sensor hub (SSC)
 * over QRTR and republishes them as an evdev motion sensor device.
 */

#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>
#include <linux/qrtr.h>
#include <linux/uinput.h>

#define SNS_CLIENT_SERVICE	400
#define QMI_SNS_CLIENT_REQ	0x20
#define QMI_SNS_CLIENT_IND	0x21
#define QMI_SNS_CLIENT_JUMBO_IND	0x22

#define SNS_SUID_REQ		512
#define SNS_SUID_EVENT		768
#define SNS_STD_SENSOR_CONFIG	513
#define SNS_STD_SENSOR_EVENT	1025

#define SNS_CLIENT_PROCESSOR_APSS	1
#define SNS_CLIENT_DELIVERY_NO_WAKEUP	1

#define SUID_LOOKUP		0xababababababababULL

/* Same resolutions as the kernel's DualSense motion sensor device. */
#define ACCEL_RES_PER_G		8192
#define GYRO_RES_PER_DEG_S	1024
#define STANDARD_GRAVITY	9.80665
/* Hub timestamps count 19.2 MHz ticks. */
#define TICKS_TO_USEC(t)	((t) * 10 / 192)

struct sensor {
	const char *type;
	int first_axis;
	double scale;
	int found;
	uint64_t suid_lo, suid_hi;
};

static struct sensor sensors[] = {
	{ "accel", ABS_X, ACCEL_RES_PER_G / STANDARD_GRAVITY },
	{ "gyro", ABS_RX, GYRO_RES_PER_DEG_S * 180.0 / M_PI },
};
#define N_SENSORS (sizeof(sensors) / sizeof(sensors[0]))

struct buf {
	uint8_t d[128];
	size_t n;
};

struct field {
	uint32_t num, wire;
	uint64_t val;
	const uint8_t *p;
	size_t len;
};

static void put_varint(struct buf *b, uint64_t v)
{
	do {
		b->d[b->n++] = (v & 0x7f) | (v > 0x7f ? 0x80 : 0);
		v >>= 7;
	} while (v);
}

static void put_varint_field(struct buf *b, uint32_t num, uint64_t v)
{
	put_varint(b, num << 3);
	put_varint(b, v);
}

static void put_fixed(struct buf *b, uint32_t num, const void *v, size_t len)
{
	put_varint(b, num << 3 | (len == 8 ? 1 : 5));
	memcpy(b->d + b->n, v, len);
	b->n += len;
}

static void put_bytes(struct buf *b, uint32_t num, const void *p, size_t len)
{
	put_varint(b, num << 3 | 2);
	put_varint(b, len);
	memcpy(b->d + b->n, p, len);
	b->n += len;
}

static const uint8_t *get_varint(const uint8_t *p, const uint8_t *end, uint64_t *v)
{
	int shift = 0;

	*v = 0;
	while (p < end && shift < 64) {
		*v |= (uint64_t)(*p & 0x7f) << shift;
		if (!(*p++ & 0x80))
			return p;
		shift += 7;
	}
	return NULL;
}

/* Returns the position after the field, or NULL at the end or on bad data. */
static const uint8_t *next_field(const uint8_t *p, const uint8_t *end, struct field *f)
{
	uint64_t key;

	if (p >= end || !(p = get_varint(p, end, &key)))
		return NULL;
	f->num = key >> 3;
	f->wire = key & 7;
	f->val = 0;
	f->p = p;
	switch (f->wire) {
	case 0:
		return get_varint(p, end, &f->val);
	case 1:
		f->len = 8;
		break;
	case 5:
		f->len = 4;
		break;
	case 2:
		if (!(p = get_varint(p, end, &f->val)))
			return NULL;
		f->p = p;
		f->len = f->val;
		break;
	default:
		return NULL;
	}
	if (f->len > (size_t)(end - f->p))
		return NULL;
	if (f->wire != 2)
		memcpy(&f->val, f->p, f->len);
	return f->p + f->len;
}

static int send_request(int sock, const struct sockaddr_qrtr *sns, uint64_t suid_lo,
			uint64_t suid_hi, uint32_t msg_id, const struct buf *payload)
{
	static uint16_t txn;
	struct buf suid = { 0 }, suspend = { 0 }, std = { 0 }, req = { 0 };
	uint8_t pkt[7 + 5 + sizeof(req.d)];
	uint16_t len;

	put_fixed(&suid, 1, &suid_lo, 8);
	put_fixed(&suid, 2, &suid_hi, 8);
	put_varint_field(&suspend, 1, SNS_CLIENT_PROCESSOR_APSS);
	put_varint_field(&suspend, 2, SNS_CLIENT_DELIVERY_NO_WAKEUP);
	put_bytes(&std, 2, payload->d, payload->n);

	put_bytes(&req, 1, suid.d, suid.n);
	put_fixed(&req, 2, &msg_id, 4);
	put_bytes(&req, 3, suspend.d, suspend.n);
	put_bytes(&req, 4, std.d, std.n);

	/* QMI request header, then one TLV carrying the length-prefixed payload. */
	pkt[0] = 0;
	txn++;
	memcpy(pkt + 1, &txn, 2);
	len = QMI_SNS_CLIENT_REQ;
	memcpy(pkt + 3, &len, 2);
	len = req.n + 5;
	memcpy(pkt + 5, &len, 2);
	pkt[7] = 1;
	len = req.n + 2;
	memcpy(pkt + 8, &len, 2);
	len = req.n;
	memcpy(pkt + 10, &len, 2);
	memcpy(pkt + 12, req.d, req.n);

	if (sendto(sock, pkt, 12 + req.n, 0, (const struct sockaddr *)sns, sizeof(*sns)) < 0)
		return -errno;
	return 0;
}

static void request_suid(int sock, const struct sockaddr_qrtr *sns, const char *type)
{
	struct buf payload = { 0 };

	put_bytes(&payload, 1, type, strlen(type));
	send_request(sock, sns, SUID_LOOKUP, SUID_LOOKUP, SNS_SUID_REQ, &payload);
}

static void request_stream(int sock, const struct sockaddr_qrtr *sns, const struct sensor *s,
			   float rate)
{
	struct buf payload = { 0 };

	put_fixed(&payload, 1, &rate, 4);
	send_request(sock, sns, s->suid_lo, s->suid_hi, SNS_STD_SENSOR_CONFIG, &payload);
}

static void emit(int fd, uint16_t type, uint16_t code, int32_t value)
{
	struct input_event ev = { .type = type, .code = code, .value = value };

	if (write(fd, &ev, sizeof(ev)) < 0)
		perror("uinput write");
}

static int create_device(void)
{
	struct uinput_setup setup = {
		.id = { .bustype = BUS_VIRTUAL },
		.name = "Qualcomm Sensor Hub Motion Sensors",
	};
	struct uinput_abs_setup abs = { 0 };
	int fd, axis;

	fd = open("/dev/uinput", O_WRONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;

	ioctl(fd, UI_SET_PROPBIT, INPUT_PROP_ACCELEROMETER);
	ioctl(fd, UI_SET_EVBIT, EV_ABS);
	ioctl(fd, UI_SET_EVBIT, EV_MSC);
	ioctl(fd, UI_SET_MSCBIT, MSC_TIMESTAMP);

	for (axis = ABS_X; axis <= ABS_RZ; axis++) {
		int gyro = axis >= ABS_RX;

		abs.code = axis;
		abs.absinfo.resolution = gyro ? GYRO_RES_PER_DEG_S : ACCEL_RES_PER_G;
		abs.absinfo.maximum = gyro ? 2000 * GYRO_RES_PER_DEG_S : 16 * ACCEL_RES_PER_G;
		abs.absinfo.minimum = -abs.absinfo.maximum;
		ioctl(fd, UI_SET_ABSBIT, axis);
		if (ioctl(fd, UI_ABS_SETUP, &abs) < 0)
			goto err;
	}

	if (ioctl(fd, UI_DEV_SETUP, &setup) < 0 || ioctl(fd, UI_DEV_CREATE) < 0)
		goto err;
	return fd;
err:
	close(fd);
	return -1;
}

static void handle_suid_event(int sock, const struct sockaddr_qrtr *sns, const uint8_t *p,
			      const uint8_t *end, float rate)
{
	struct sensor *s = NULL;
	struct field f, sf;
	const uint8_t *q;
	size_t i;

	while ((p = next_field(p, end, &f))) {
		if (f.num == 1 && f.wire == 2) {
			for (i = 0; i < N_SENSORS; i++)
				if (strlen(sensors[i].type) == f.len &&
				    !memcmp(sensors[i].type, f.p, f.len))
					s = &sensors[i];
		} else if (f.num == 2 && f.wire == 2 && s && !s->found) {
			q = f.p;
			while ((q = next_field(q, f.p + f.len, &sf))) {
				if (sf.num == 1)
					s->suid_lo = sf.val;
				else if (sf.num == 2)
					s->suid_hi = sf.val;
			}
			s->found = 1;
			request_stream(sock, sns, s, rate);
			fprintf(stderr, "%s: streaming at %g Hz\n", s->type, rate);
		}
	}
}

static void handle_sensor_event(int uinput, const struct sensor *s, uint64_t timestamp,
				const uint8_t *p, const uint8_t *end)
{
	struct field f;
	float v[3];
	int n = 0, i;

	while ((p = next_field(p, end, &f))) {
		if (f.num != 1)
			continue;
		if (f.wire == 2) {
			for (; n < 3 && (size_t)(n + 1) * 4 <= f.len; n++)
				memcpy(&v[n], f.p + n * 4, 4);
		} else if (f.wire == 5 && n < 3) {
			memcpy(&v[n++], f.p, 4);
		}
	}
	if (n != 3)
		return;

	for (i = 0; i < 3; i++)
		emit(uinput, EV_ABS, s->first_axis + i, lround(v[i] * s->scale));
	emit(uinput, EV_MSC, MSC_TIMESTAMP, (uint32_t)TICKS_TO_USEC(timestamp));
	emit(uinput, EV_SYN, SYN_REPORT, 0);
}

static void handle_indication(int sock, int uinput, const struct sockaddr_qrtr *sns,
			      const uint8_t *p, const uint8_t *end, float rate)
{
	const struct sensor *s = NULL;
	uint64_t suid_lo = 0, suid_hi = 0, timestamp;
	uint32_t msg_id;
	struct field f, ef;
	const uint8_t *q, *payload, *payload_end;
	size_t i;

	while ((p = next_field(p, end, &f))) {
		if (f.wire != 2)
			continue;
		if (f.num == 1) {
			q = f.p;
			while ((q = next_field(q, f.p + f.len, &ef))) {
				if (ef.num == 1)
					suid_lo = ef.val;
				else if (ef.num == 2)
					suid_hi = ef.val;
			}
			for (i = 0; i < N_SENSORS; i++)
				if (sensors[i].found && sensors[i].suid_lo == suid_lo &&
				    sensors[i].suid_hi == suid_hi)
					s = &sensors[i];
		} else if (f.num == 2) {
			msg_id = 0;
			timestamp = 0;
			payload = payload_end = NULL;
			q = f.p;
			while ((q = next_field(q, f.p + f.len, &ef))) {
				if (ef.num == 1)
					msg_id = ef.val;
				else if (ef.num == 2)
					timestamp = ef.val;
				else if (ef.num == 3 && ef.wire == 2) {
					payload = ef.p;
					payload_end = ef.p + ef.len;
				}
			}
			if (!payload)
				continue;
			if (msg_id == SNS_SUID_EVENT)
				handle_suid_event(sock, sns, payload, payload_end, rate);
			else if (msg_id == SNS_STD_SENSOR_EVENT && s)
				handle_sensor_event(uinput, s, timestamp, payload, payload_end);
		}
	}
}

/* Indications carry the client id in TLV 1 and the event message in TLV 2. */
static void handle_qmi(int sock, int uinput, const struct sockaddr_qrtr *sns,
		       const uint8_t *pkt, size_t len, float rate)
{
	const uint8_t *p = pkt + 7, *end = pkt + len;
	uint16_t msg_id, tlv_len;
	size_t prefix;

	if (len < 7 || pkt[0] != 4)
		return;
	memcpy(&msg_id, pkt + 3, 2);
	if (msg_id == QMI_SNS_CLIENT_IND)
		prefix = 2;
	else if (msg_id == QMI_SNS_CLIENT_JUMBO_IND)
		prefix = 4;
	else
		return;

	while (end - p >= 3) {
		memcpy(&tlv_len, p + 1, 2);
		if (tlv_len > end - p - 3)
			return;
		if (p[0] == 2 && tlv_len >= prefix)
			handle_indication(sock, uinput, sns, p + 3 + prefix, p + 3 + tlv_len, rate);
		p += 3 + tlv_len;
	}
}

int main(int argc, char **argv)
{
	float rate = argc > 1 ? strtof(argv[1], NULL) : 200;
	struct sockaddr_qrtr self, from, sns = { 0 };
	struct qrtr_ctrl_pkt ctrl = { 0 };
	socklen_t alen = sizeof(self);
	uint8_t pkt[8192];
	struct pollfd pfd;
	int sock, uinput;
	ssize_t n;
	size_t i;

	sock = socket(AF_QIPCRTR, SOCK_DGRAM | SOCK_CLOEXEC, 0);
	if (sock < 0 || getsockname(sock, (struct sockaddr *)&self, &alen) < 0) {
		perror("qrtr socket");
		return 1;
	}

	self.sq_port = QRTR_PORT_CTRL;
	ctrl.cmd = QRTR_TYPE_NEW_LOOKUP;
	ctrl.server.service = SNS_CLIENT_SERVICE;
	if (sendto(sock, &ctrl, sizeof(ctrl), 0, (struct sockaddr *)&self, sizeof(self)) < 0) {
		perror("qrtr lookup");
		return 1;
	}

	uinput = create_device();
	if (uinput < 0) {
		perror("uinput");
		return 1;
	}

	pfd.fd = sock;
	pfd.events = POLLIN;
	for (;;) {
		if (poll(&pfd, 1, 1000) < 0 && errno != EINTR) {
			perror("poll");
			return 1;
		}

		if (!(pfd.revents & POLLIN)) {
			for (i = 0; sns.sq_family && i < N_SENSORS; i++)
				if (!sensors[i].found)
					request_suid(sock, &sns, sensors[i].type);
			continue;
		}

		alen = sizeof(from);
		n = recvfrom(sock, pkt, sizeof(pkt), 0, (struct sockaddr *)&from, &alen);
		if (n < 0) {
			perror("qrtr recv");
			return 1;
		}

		if (from.sq_port == QRTR_PORT_CTRL) {
			if ((size_t)n < sizeof(ctrl))
				continue;
			memcpy(&ctrl, pkt, sizeof(ctrl));
			if (ctrl.server.service != SNS_CLIENT_SERVICE)
				continue;
			if (ctrl.cmd == QRTR_TYPE_NEW_SERVER && !sns.sq_family) {
				sns.sq_family = AF_QIPCRTR;
				sns.sq_node = ctrl.server.node;
				sns.sq_port = ctrl.server.port;
			} else if (ctrl.cmd == QRTR_TYPE_DEL_SERVER && sns.sq_family) {
				fprintf(stderr, "sensor service went away\n");
				return 1;
			}
			continue;
		}

		handle_qmi(sock, uinput, &sns, pkt, n, rate);
	}
}
