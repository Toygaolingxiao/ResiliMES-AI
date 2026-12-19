# 产品架构

现行产品边界以 [`ARCHITECTURE.md`](ARCHITECTURE.md) 为准。

ResiliMES 是晶圆厂排程系统。对外交付一份带证据的 `ScheduleOutput`。计划、优先度、排程、复算、解释、页面按模块分开。仿真器只提供评价用的工厂时钟和 KPI。

不单独立实时派工产品。机台视角和批次流向是计划的两个视图。

与 SAP PP、MES、EAP 的边界仍是：订单和粗计划在 ERP，批次履历和设备通信在 MES/EAP，ResiliMES 读主数据与在制，写出排程结果。事件接入、MES 写回、独立 what-next 服务仍未做，缺口见 [`roadmap/GAP_INVENTORY.md`](roadmap/GAP_INVENTORY.md)。
