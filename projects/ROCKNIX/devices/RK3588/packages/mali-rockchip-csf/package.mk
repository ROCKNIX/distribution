# SPDX-License-Identifier: GPL-2.0
# Copyright (C) 2026 ROCKNIX (https://github.com/ROCKNIX)

PKG_NAME="mali-rockchip-csf"
PKG_LICENSE="GPL"
PKG_SITE="https://github.com/ginkage/mali-dkms"
PKG_LONGDESC="mali-rockchip-csf: Linux drivers for Mali Valhall CSF GPUs"
PKG_TOOLCHAIN="manual"
PKG_IS_KERNEL_PKG="yes"
# Updating this package may need syncing kernel patches from the same repository
PKG_VERSION="b2fceb4b22073111f9bc3ca288490c9516388d8e"
PKG_SHA256="470a680b3461e5bb824c49ba824cb0414058684cfb83513e6b52cb7462abd565"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"

make_target() {
  kernel_make KDIR=$(kernel_path) -C ${PKG_BUILD}/drivers/gpu/arm/valhall/ \
	  CONFIG_MALI_VALHALL=m   CONFIG_MALI_VALHALL_CSF_SUPPORT=y \
	  CONFIG_MALI_VALHALL_GATOR_SUPPORT=y \
	  CONFIG_MALI_VALHALL_REAL_HW=y   CONFIG_MALI_VALHALL_DEVFREQ=y \
	  CONFIG_MALI_VALHALL_EXPERT=y CONFIG_MALI_VALHALL_PLATFORM_NAME=rk \
	  KCFLAGS=" -DCONFIG_MALI_CSF_INCLUDE_FW=1"
}

makeinstall_target() {
  KMOD_FILE=${PKG_BUILD}/drivers/gpu/arm/valhall/valhall_kbase.ko

  mkdir -p ${INSTALL}/$(get_full_module_dir)/${PKG_NAME}
  cp ${KMOD_FILE} ${INSTALL}/$(get_full_module_dir)/${PKG_NAME}/
}
