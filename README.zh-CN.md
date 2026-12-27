# STEP 几何体积差异审计

这是用于同一坐标系下两个 STEP 单实体的**离线筛查工具**，不是几何等价
证明。项目发起人：gagezhang。基于 Open CASCADE Technology（OCCT），版权属于 OPEN CASCADE SAS；仅发布原创源码及合成样例，不重新分发依赖二进制。

在 60×40×8 mm 的板件上分别布置两组中心对称、互不重叠的半径
3 mm 通孔。两份 AP242 文件重新导入后，体积、面积、质心、包围盒和
拓扑计数全部一致，但其对称差体积为 **904.778684 mm³**（约为并集体积的
4.7124%），与独立解析公式 288π mm³ 一致。另一个正对照反转两次切孔
的先后顺序，文件哈希不同，但测得体积差为零。几何一致也不能证明原始
特征历史一致。以上仅为原创合成反例，并非供应商实测。

```sh
python -m pip install -r requirements.txt
python -m unittest -v test_stepdelta.py
python stepdelta.py fixtures/a.step fixtures/b.step \
  --frame-id synthetic-mm-v1 --volume-budget-mm3 0.01 \
  --numeric-epsilon-mm3 0.000001 --tolerance-budget-mm 0.001
```

默认依赖为已实测的 cadquery-ocp-novtk 8.0.1.2.0，独立安装；安装版本、哈希及上游许可文件清单见 receipts/dependency.json。该示例退出码 1 表示检测到体积差异；改成 `fixtures/same.step` 返回 0，
表示测量处于声明体积预算内，而不是证明完全等价。退出码 2 为无法判断，
例如不支持的输入、数值校验失败、阈值附近或超时。

仅支持明确毫米单位且成功导入为单闭合正体积实体的 STEP 文件；坐标系
由调用者明确声明，不能自动推定。记录 SHA-256、体积、面积、质心、
包围盒、拓扑计数，并通过双向布尔差与交集的体积守恒作数值一致性检查。
阈值由实际订单或技术合同定义，示例值不是行业验收标准。对于不可信的
文件须另设隔离环境和资源限制，工作进程超时不是安全沙箱。

近阈值、小面积局部偏差、原生可编辑性、尺寸约束/PMI、装配依赖、操作
历史和实际重建仍需要单独核验。FreeCAD 1.0.0 和 OCP 两条调用路径均通过
该反例，但共享 OCCT 7.8.1 内核，不构成两个独立几何内核的验证。

完整方法、来源、复现说明见 [英文 README](README.md)。
