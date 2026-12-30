# Nixie;Meter

将数字或公开 JSON 接口的读数渲染为一张自包含的 ZM1082 像素辉光管 SVG。

![辉光管读数](./nixie.svg)

在当前目录任选一条运行。需要 Python 3.10 或更高版本，无需安装第三方库。

```bash
python render.py 1.048596
python render.py "https://api.github.com/repos/AstrBotDevs/AstrBot" stargazers_count
```

第一条直接画数字，`-007.50` 这样的写法也会保留。第二条读取 AstrBot 的 GitHub 星标数。两条命令都更新同一张 `nixie.svg`。数值不变或取数失败时，保留原图。

换成自己的公开 JSON 接口时，把网址和字段名一起换掉。例如 `{"data":[{"count":42}]}` 对应 `data.0.count`。接口直接返回数字时，省略字段名。

## ZM1082 素材

[透明单管](./zm1082/)：`0` 到 `9`、`point`（小数点）、`plus`（正号）、`minus`（负号），每张 104 × 260 像素。脚本将每管显示为 52 × 130 像素。

[原尺寸图集](./zm1082-sheet.png) 从左到右为 `0123456789.+-`，每格 268 × 670 像素，无间隔。[固定示例](./zm1082-preview.png) 显示 `1.048596`，脚本只更新 `nixie.svg`。

参考 Cestmir Hybl（Teslaton）放入公有领域的 [ZM1082 实拍](https://commons.wikimedia.org/wiki/File:ZM1082_operating_animation_front_250px.gif)，由绘图模型转绘、补字后统一分切。小数点和正负号为显示需要额外添加，并非实物自带。

## 在 GitHub 上定时更新（可选）

把 `refresh.yml.example` 复制为 `.github/workflows/nixie.yml`，修改其中的网址和字段名，再提交到默认分支。启用后，工作流每 6 小时运行一次，也可在 Actions 页面手动运行。工作流需要向该分支推送图片的权限。
