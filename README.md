让你的魅蓝 Note 6 正常使用中国联通（china unicom）进行高清通话（volte），收发短信，4G上网
我使用国行Flyme7.3进行提取mbn文件
测试设备：魅蓝 Note 6 （m1721） 3+32 国行
测试日期：2026年12月19日
重要：本模块不包含的部分（当前设备上已验证的生效条件）
最终“HD 亮起 + 通话/短信正常”是多项改动叠加的结果
1.CarrierConfig 缓存补丁，`CarrierConfig.apk` 的 assets 本身没有 `carrier_config_46001.xml`
2.在Flyme7系统IMS APN自动载入3gnet / 3gwap / mms
3.qcril SW-MBN 选择属性，`persist.radio.sw_mbn_volte=1`、`persist.radio.sw_mbn_openmkt=1`。首次让新版 MBN 被 qcril 重新识别时还需临时设置 `persist.radio.sw_mbn_update=1`、`persist.radio.sw_mbn_loaded=0`，重启后 qcril 重建数据库，再把 `sw_mbn_update` 设回 0
4.`settings put global volte_vt_enabled 0` 再 `1`，用于让 ImsManager 重新下发 VoLTE feature 配置（部分情况下需要重启后才看到 `isVolteAvailable=true` 和 HD 图标）

感谢DSH1214辅助与学校放假时间瞄~
