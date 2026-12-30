# 矩形板孔位约束审计

项目发起：gagezhang。

这是一个 Code-to-CAD 几何奖励设计的合成反例，而非训练完成的 RL 模型。
120.5 mm 宽、60 mm 高、8 mm 厚的板上有四个直径 8 mm 的通孔。
正确孔位的 X 坐标为 10、110.5 mm；若将阵列间距向下取整，则为
10.25、110.25 mm。每个孔位置偏差 0.25 mm，但面积、体积、质心及包围盒不变。

通过真实 STEP 导出、重新读入、独立的圆柱孔位置匹配、材料布尔差集验证，
可以区分这两种几何结果。单一总量指标不能替代孔位约束。固定坐标系下，
CLI 输出 0（符合本研究的限定几何约束）、1（确认不符合）、2（无法判定）。
孔心与半径容差均为 0.05 mm；全局布尔差集还有数值容差，不能理解为数学绝对证明。

```sh
python audit.py correct.step --width 120.5
python audit.py rounded.step --width 120.5
python -m unittest -v test_audit.py
python reproduce.py --full --output /tmp/plate-full-receipt.json
python verify_receipt.py full-receipt.json
```

仅测试一种合成板件族，不代表实际制造公差、其他 CAD 几何、原生设计历史、
SolidWorks 参数化可编辑性、模型训练效果或供应商验收。FreeCAD 与 CadQuery
均基于 OCCT，因此双软件结果不是双独立几何内核。详见英文说明和运行记录。

**实测结果：** 246 对真实 STEP，正确样本 246/246 通过。取整变体中
41 个整数宽度及 41 个容差内的分数宽度通过，其余 164 个孔位超差样本被拒绝；
全部取整变体的四项总量指标仍相同（在数值容差内）。
120.5 mm 样本的实际布尔对称差体积为 127.97916361384921 mm³，
与独立解析及数值积分一致。另有八种控制样本、六项单元测试及三种 CLI 退出状态通过检查。
