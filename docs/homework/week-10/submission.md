# 作业系统填写文本

仓库：https://github.com/jz0530/microservices-practice-2412190609

## 1. 配置中心
已为用户和订单服务接入 Nacos Config，集中管理 JWT 有效期与允许下单开关，按服务名和环境导入非敏感 YAML 配置。通过管理员只读接口核对两用户实例和订单服务实际读取的 Data ID、Group 和配置值，并验证登录及下单行为。真实密码与签名密钥仍由本地环境提供。
配图：01-config-code.png、02-nacos-config.png、03-config-refresh.png。

## 2. 多环境配置
已建立 dev 和 test 配置，分别使用服务名-dev.yaml、服务名-test.yaml 及 PERSONAL_CONFIG_dev、PERSONAL_CONFIG_test 分组。测试部署使用独立 Compose 项目、网络、Nacos 和数据库数据卷。实测 dev 的 JWT 有效期为3600秒、test 为600秒，修改非当前环境配置不影响运行中服务。另提供 prod 命名和参数模板，未宣称部署生产环境。完整 Data ID、Group 和用途记录在 docs/configuration.md。

## 3. 动态配置验证
从仓库根目录运行 bash scripts/config-test.sh，两套环境均验证通过。修改 Nacos 后，两用户实例新签发 JWT 的有效期自动变为900秒；关闭下单开关返回503，订单未新增且商品未被占用，开启后下单返回201。刷新前后服务启动时间不变，无需重新打包或重启；脚本结束恢复原配置，失败返回非零状态。
配图：03-config-refresh.png、04-config-business.png。

## 4. 安全配置
真实数据库密码、Nacos 凭据、JWT 签名密钥及演示账号密码仅通过本地 .env 或进程环境变量提供，不写入 Nacos 示例和 Git。已提供不含真实密钥的 .env.example，并在 README 说明复制、填写和随机生成变量的方法。配置读取接口只允许管理员访问，采用非敏感字段白名单；测试输出隐藏密码和完整 Token。
