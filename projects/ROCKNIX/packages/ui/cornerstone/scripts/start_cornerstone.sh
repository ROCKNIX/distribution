#!/bin/sh
# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026-present ROCKNIX (https://github.com/ROCKNIX)

. /etc/profile

case "$(get_setting rocknix.bottomscreen.type)" in
  cc|vc_cc) exec /usr/bin/cornerstone ;;
esac
