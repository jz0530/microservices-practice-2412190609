# 期末项目数据库边界

| 业务服务 | 数据库 | 数据归属 |
|---|---|---|
| 用户 | user-mysql / trade_user | 用户资料和登录账号 |
| 商品 | product-mysql / trade_product | 商品与占用状态 |
| 订单 | order-mysql / trade_order | 订单 |
| 通知 | notification-mysql / trade_notification | 订单通知 |
| 履约 | fulfillment-mysql / trade_fulfillment | 面交预约与交接状态 |

同一个服务的多个应用实例连接自己的同一个数据库。跨服务通过 API 或事件协作，每个服务只负责读写归自己管理的数据。

## 期末隔离部署

按 [README](../README.md) 叠加 test、通知 MySQL 和履约配置，启动 `cyy-trade-handoff-check`。五个 MySQL 容器分别使用独立账号和命名卷，通过 Compose 内部网络提供服务。原通知数据卷有独立的历史用途，切换到期末通知 MySQL 时不会自动迁移历史通知。
