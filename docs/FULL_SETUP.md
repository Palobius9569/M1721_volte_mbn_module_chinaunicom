# 完整生效条件与手动复现步骤

本文记录 2026-12-19 在魅蓝 Note6（Flyme 7.1.1.0G、Android 7.1.2、中国联通 SIM、Magisk 30.7）上最终得到 HD、短信和通话均正常的完整组合。
本模块 `m6n_volte_mbn_module-v1.0.0.zip` 只包含其中第 1 步（MBN 覆盖 + `ro.meizu.voip.support`）。
下面其余步骤是在设备 `/data` 中已完成的补丁，供清数据后复现参考；顺序是在本机实际执行过的顺序，不保证所有固件版本都能一次成功。

> 建议先备份关键文件，再操作。修改系统数据分区前请确保有 Magisk root。

## 0. 背景

- `CarrierConfig.apk` 的 assets 中不存在 `carrier_config_46001.xml`；原缓存只有 21 个 Meizu 厂商默认键，没有 `carrier_volte_available_bool`，AOSP 默认即 false。
- 原 46001 APN 只有 3gnet、3gwap、mms，没有 `ims`。
- `/data/misc/radio/qcril.db` 的 `qcril_sw_mbn_mcc_mnc_table` 把 460/01 映射到 `AA_CU_mcfg_sw.mbn`，其原始 `VOLTE_INFO` 为 **NOV**；替换 MBN 后变为 **VOLTE**。
- 仅仅补其中任意一项都不够；最终是“CarrierConfig + IMS APN + VoLTE MBN + ro.meizu.voip.support + feature 重新下发”共同生效。

## 1. 安装模块（MBN 覆盖 + ro 属性）

将 `m6n_volte_mbn_module-v1.0.0.zip` 通过 Magisk App 或 `magisk --install-module` 安装后重启。
重启后检查：

```sh
adb shell su -c "ls -l /system/etc/firmware/modem_config/AA1/AA_CU_mcfg_sw.mbn"   # 32972 bytes
adb shell getprop ro.meizu.voip.support                                             # true
```

首次安装（或换 MBN 后）让 qcril 重新识别：

```sh
adb shell su -c "setprop persist.radio.sw_mbn_volte 1"
adb shell su -c "setprop persist.radio.sw_mbn_openmkt 1"
adb shell su -c "setprop persist.radio.sw_mbn_update 1"
adb shell su -c "setprop persist.radio.sw_mbn_loaded 0"
adb reboot
# 等数据重连后：
adb shell su -c "setprop persist.radio.sw_mbn_update 0"
```

成功标志：在 root shell 看 qcril 数据库（可复制到 /data/local/tmp 后用 sqlite3/Python 查）：

```
qcril_sw_mbn_mcc_mnc_table:
  /etc/firmware/modem_config/AA1/AA_CU_mcfg_sw.mbn, 460, '01', 'VOLTE', OPENMKT, COMMERC
```

## 2. CarrierConfig 缓存补丁

文件（用实际 ICCID 替换 89860121801455449914）：

```
/data/user_de/0/com.android.phone/files/carrierconfig-com.android.carrierconfig-89860121801455449914.xml
```

把下面这些键加入 `<bundle_data>…</bundle_data>` 内（布尔键的形式 `<boolean name="..." value="true" />`）：

```xml
<boolean name="carrier_volte_available_bool" value="true" />
<boolean name="carrier_vt_available_bool" value="true" />
<boolean name="carrier_wfc_ims_available_bool" value="false" />
<boolean name="carrier_volte_provisioning_required_bool" value="false" />
<boolean name="carrier_volte_tty_supported_bool" value="false" />
<boolean name="carrier_allow_turnoff_ims_bool" value="true" />
<boolean name="carrier_ims_gba_required_bool" value="false" />
<boolean name="editable_enhanced_4g_lte_bool" value="true" />
<boolean name="enhanced_4g_lte_title_variant_bool" value="false" />
<boolean name="hide_ims_apn_bool" value="false" />
<boolean name="carrier_use_ims_first_for_emergency_bool" value="true" />
<int name="volte_replacement_rat_int" value="0" />
```

本机还创建了同内容副本 `…-89860121801455449914-46001.xml`（即原文件名后加 `-46001`）。
写回时保持 owner 1001:1001、mode 0600、SELinux `u:object_r:radio_data_file:s0`。
重启后验证：

```sh
adb shell dumpsys carrier_config | grep carrier_volte_available_bool
```

## 3. 添加联通 IMS APN

原 telephony.db 无 46001 的 ims APN。具备 root 时用 content provider 插入（本机新增行 `_id=1598`）：

```sh
content insert --uri content://telephony/carriers \
  --bind name:s:ims --bind numeric:s:46001 --bind mcc:s:460 --bind mnc:s:01 \
  --bind apn:s:ims --bind type:s:ims --bind protocol:s:IPV4V6 --bind roaming_protocol:s:IP \
  --bind authtype:i:-1 --bind carrier_enabled:i:1 --bind user_visible:i:1 \
  --bind read_only:i:0 --bind edited:i:0 --bind sourcetype:i:0 --bind sub_id:i:-1
```

验证的 APN 行：`name=ims, apn=ims, type=ims, numeric=46001, mcc=460, mnc=01, protocol=IPV4V6, roaming_protocol=IP, carrier_enabled=1, user_visible=1, sub_id=-1`。
（当前设备的 telephony.db 已含该行。）

## 4. 触发 VoLTE feature

```sh
adb shell settings put global volte_vt_enabled 0
# 等 2–3 秒
adb shell settings put global volte_vt_enabled 1
```

在本机，完成这一步后：
- `isVolteAvailable()` / `isVideoTelephonyAvailable()` 变为 true；
- `mRilImsRadioTechnology` 变为 14（LTE），ServiceState CSS 变为 supported；
- Connectivity 中有 uid 1000 的 IMS NetworkRequest（`Capabilities: IMS&TRUSTED&NOT_VPN`）；
- 出现带公网 IPv6 的 IMS PDN 接口（rmnet_data6/7，编号重启会变）；
- 状态栏 4G LTE 旁出现 HD 标识，短信、语音通话正常。

注意：部分操作后需要重启才看到 feature 生效。测试中曾观察到 IMS 接口在重启后编号变化、早期某些字段读数滞后。

## 5. 验证清单

- [x] 状态栏出现 HD 标识（15:42 截屏，通话后 15:46 仍显示）
- [x] 短信收发正常（用户确认）
- [x] 实际语音通话正常：通话记录 15:45:32 呼出、时长 8 秒
- [x] 通话后仍驻留 LTE，`mRilImsRadioTechnology=14`、CSS supported
- [x] dumpsys carrier_config 中含 `carrier_volte_available_bool=true`
- [x] qcril DB 中 460/01 的 `VOLTE_INFO=VOLTE`
- [x] `ro.meizu.voip.support=true`

注意：`service call phone 120` 的返回值在本机表现为 false，与 HD 图标/实际通话矛盾；它的事务号并不对应 Meizu 修改后的 `isImsRegistered`，不能作为判定依据。`persist.radio.calls.on.ims` 也一直为 0，同样不代表未生效。

## 6. 关键备份（本机）

- 原始 CarrierConfig 缓存：`work\logs\device\carrierconfig-com.android.carrierconfig-89860121801455449914.xml`
- 原始 telephony.db：`work\logs\device\telephony_readonly.db`
- 原始 qcril.db：`work\logs\device\qcril_readonly.db`
- 原始 AA1 MBN：`work\backup\AA1\AA_CU_mcfg_sw.mbn`（SHA-256 56f88eb8…）
