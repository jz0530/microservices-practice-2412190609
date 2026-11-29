# 第10周：Nacos Config 与多环境

## 配置中心

用户与订单服务新增 Nacos Config 依赖，按服务名和环境导入配置。
集中管理 JWT 有效期与允许下单开关。示例位于 `nacos-config/`；真实凭据仍留在本地环境。
命令：`bash scripts/start-week10.sh dev`，随后 `bash scripts/config-test.sh`。
2026-11-29 实际完成 dev/test 两套环境验证，结果见下方。

## 多环境配置

dev/test 使用独立 Data ID、Group，测试部署另用 Compose 项目、网络与数据卷。
完整命名表和 prod 模板边界见 [configuration.md](../../configuration.md)。
命令：`bash scripts/start-week10.sh test`；使用文档中的 test 地址变量运行验证。

## 动态配置验证

`@RefreshScope` 更新 JWT 签发参数和下单开关。脚本读取实际服务响应并验证业务效果，
对比刷新前后的 JVM 启动时间，证明无需重启或重新打包。
命令：仓库根目录运行 `bash scripts/config-test.sh`。脚本结束恢复原配置，任何断言失败非零退出。

## 安全配置

`.env` 不提交，`.env.example` 提供变量名及占位符，README 说明设置方式。
Nacos 仅管理非敏感参数；只读配置接口要求 ADMIN，响应采用字段白名单。
命令：`git ls-files .env` 应无输出，`git check-ignore .env` 应显示 `.env`。

## 截图计划

使用真实 VS Code、Nacos 控制台和终端截图，不生成仿真界面。
1. `01-config-code.png`：用户/订单服务配置导入、Data ID/Group 和刷新代码。
2. `02-nacos-config.png`：Nacos 配置列表中的 dev/test Data ID 和 Group。
3. `03-config-refresh.png`：配置刷新前后值、JWT 有效期和进程启动时间。
4. `04-config-business.png`：禁止下单 503、订单未新增、恢复 201、配置恢复和 PASS ALL。
实际截图尚待完成，当前不能视作截图已提交。

## 实际验证结果（2026-11-29）

- 用户服务 9 项、订单服务 16 项测试，共 25 项，Failures=0、Errors=0。见 `test-output.txt`，未把以前运行的其他服务测试计入本次数量。
- dev 实际读取 `user-service-dev.yaml` / `order-service-dev.yaml`，Group 为 `PERSONAL_CONFIG_dev`，JWT 初始有效期 3600 秒。
- test 独立项目实际读取 `user-service-test.yaml` / `order-service-test.yaml`，Group 为 `PERSONAL_CONFIG_test`，JWT 初始有效期 600 秒。
- 两环境均完成动态变为 900 秒、检查新 Token 的 exp-iat 并经网关验签访问成功。
- 修改非当前环境的配置，运行中服务值保持不变；两个用户实例均检查到。
- 下单开关关闭后返回 503、无新增订单、商品保持 AVAILABLE；开启后返回 201、商品 RESERVED。
- 刷新前后三个业务实例的 JVM 启动时间保持一致；原配置内容和实际服务值最终恢复。正常运行日志见 `config-dev-output.txt` 和 `config-test-output.txt`。
- 测试项目使用独立的 Nacos/数据库数据卷和网络，验证后停止；开发环境恢复运行，供原始截图使用。

截图仍需用户在实际 VS Code、Nacos 页面和终端截取并保存；没有用生成的图片替代运行证据。

- 原有认证回归脚本实际 PASS ALL，见 auth-regression.txt。将网关地址改为不可连接地址时，配置脚本退出码为 1，见 failure-exit.txt。
