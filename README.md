# Lao A · A 股盘后复盘

`board/` 是可独立运行的龙虎榜采集器和离线交互页面。`radar/` 是情绪、板块、接力、龙头补跌、竞价与催化研究的程序和可视化模板。两个模块分别标明数据日期。龙虎榜更新不改写历史情绪快照，不发起模型请求。仓库不含用户凭据、原始面板、模型输出或最新交易日快照。

## 运行龙虎榜

Python 3.9 及以上版本，Linux 或 macOS，需要系统时区数据。北京时间 16:30 后运行以下命令。

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -B board/update.py --state state --out public
python3 -B -m unittest discover -s tests
```

打开 `public/龙虎榜.html`。同目录提供逐股、逐榜席位、席位汇总三个 CSV 以及最新成功的 status.json。可将已生成的情绪页面放在同一目录，页面间用相对链接跳转。初次拉取最近 14 个交易日，前四日用于五日观察池预热。随后复用本地归档，并重取最新日以检查迟发数据。用 `--offline` 重建本地归档，用 `--as-of YYYY-MM-DD` 和单独的输出目录回看。在线日历只请求最近 40 个交易日。为防误用，在线模式限制当天 16:30 前发布及写回旧日期。

### 核对方式

- 腾讯上证指数日线确认交易日。东方财富交易公开信息的主榜、买榜、卖榜、机构汇总按交易日获取，最新日另与深交所交易公开信息索引核对总条数。休市、未发布、数据校验失败时保留原报告，详见任务日志。来源接口和字段可能调整，不能保证每次都按时发布。
- 主榜限定 A 股，用证券代码、市场、日期、榜单 ID 关联明细。金额以分核算，CSV 以元列示。买卖榜相同记录按重复次数一一抵消。沪市同一实名营业部的互补单边记录可合并，匿名机构保留原行。买一至买五、卖一至卖五按对应金额降序生成。净额按披露金额作差，未披露一侧为空。
- 同股同日重复原因且单日榜明细和合计相同才合并。累计、未知区间和存在包含关系的投资者分类榜只供逐榜查看。常规榜须与主表核对。机构表如无对应条目会提示并采用席位明细，金额不符时停止发布。没有北交所当日全量索引的独立核验。
- [固定观察组](board/watch.json) 和近五个交易日的东财涨停池、炸板池、上榜股取并集。未上榜保持空值。机构专用不代表可持续追踪的同一个机构。沪股通、深股通分开列示。营业部按披露全名聚合，历史关联取 [Tushare 游资名录公开示例](https://www.tushare.pro/document/2?doc_id=311) 的一部分，存于本地，按周刷新。仅全名和两个显式旧称映射，标签为当期查得的历史线索，不能据此识别账户、判断交易动机或计算真实持仓。标签不是历史时点已知的回测因子。
- 公开来源包括 [东财交易公开信息](https://data.eastmoney.com/stock/tradedetail.html)、[深交所](https://www.szse.cn/)、东财涨停及炸板池、腾讯行情。遵守各数据源许可和使用限制。本工具只供复盘研究。

## 情绪与主题研究

参见 [模块说明](radar/README.md) 和 [统计口径](radar/protocol.md)。计算研究面板需 requirements-research.txt 和各研究数据文件。既有离线分发包可重建历史页面，单独克隆仓库不含该包。可将授权的 radar.json、comment.json、stats.json、robust.json、micro.json、catalyst.json、intraday.json 放入 radar 后执行 `python3 -B radar/build.py public --cached`。研究程序不会因龙虎榜采集而刷新。需要调用中转站时单独设置环境变量，禁止提交密钥。

## 服务器部署

`deploy/` 提供 Ubuntu、systemd 和 Nginx 示例。服务使用非特权账户 ubuntu，代码目录 /home/ubuntu/Lao_A。若使用其他账户或路径，先调整 service 文件。按实际 Python 环境安装 requests，站点目录只放发布页面和导出表，归档目录禁止对外提供。

```sh
sudo install -d -o ubuntu -g ubuntu -m 0700 /var/lib/lao-a
sudo install -d -o ubuntu -g ubuntu -m 0755 /var/www/lao-a
sudo install -m 0644 deploy/lao-a.service deploy/lao-a.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start lao-a.service
sudo systemctl enable --now lao-a.timer
systemctl list-timers lao-a.timer
sudo journalctl -u lao-a.service -n 20 --no-pager
```

先使用 htpasswd 或其他兼容工具在服务器建立 /etc/nginx/lao-a.htpasswd，采用独立网页密码，仅允许 root 和 Nginx 工作进程读取。将 deploy/lao-a.nginx 放到 Nginx 的 snippets 目录，在现有 HTTPS server 内单独 include 并在配置检查通过后平滑重载。/lao-a/ 默认打开龙虎榜页面。先备份现有配置，必要时移除该 include 并重新检查和加载。定时器按上海时间工作日 16:35、17:05、17:35、18:35 重新核对当日数据。程序根据实际交易日跳过休市。服务只执行本地已部署版本，不自动执行远端新增代码。更新时在工作区干净的条件下执行 `git pull --ff-only`，复核变更后再部署。界面测试可用 Playwright 和 Chromium 执行 `node tests/ui.cjs public`，需要两份页面和完整十日样本。

前端依赖 ECharts 5.6 和 Lucide 0.468，许可证保留在 notices 目录。
