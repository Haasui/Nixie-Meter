<h1 align="center">Nixie;Meter</h1>

<p align="center">
  <img src="./zm1082-preview.png" width="416" alt="ZM1082 辉光管显示 1.048596">
</p>

<p align="center">将固定数字或公开 JSON 接口的读数渲染为可独立使用的辉光管 SVG。</p>

## 快速开始

[render.py](./render.py) 需要 Python 3.10 或更高版本，仅使用标准库。在仓库根目录运行：

```bash
python render.py
```

默认配置离线生成两张图片：[worldline.svg](./output/worldline.svg)（`1.048596`）和 [score.svg](./output/score.svg)（`+008`）。

在仓库根目录的 README 中引用图片：

```markdown
![辉光管读数](./output/score.svg)
```

跨仓库引用时，请使用访客可访问的原始文件地址（Raw）。

## 数据源配置

[config.json](./config.json) 是非空 JSON 对象。每个顶层键对应一张 `output/<图片名>.svg`。修改配置后，重新运行 `python render.py`。

示例：`worldline` 显示固定读数，`score` 显示 [AstrBot 仓库的 Star 数](https://api.github.com/repos/AstrBotDevs/AstrBot)。

```json
{
  "worldline": { "source": "1.048596" },
  "score": {
    "source": "https://api.github.com/repos/AstrBotDevs/AstrBot",
    "field": "stargazers_count",
    "theme": "zm1082"
  }
}
```

| 字段 | 类型 | 默认值 | 用途 |
| --- | --- | --- | --- |
| `source` | 数字或字符串 | 无，必填 | 固定读数或无需认证的 HTTP(S) GET 接口地址。 |
| `field` | 字符串 | `""` | 接口返回对象或数组时必填，指定取值路径。 |
| `theme` | 字符串 | `zm1082` | 该图片使用的[主题](#自定义主题)名称。 |

`field` 用点号连接字段名和从 `0` 开始的数组下标。例如，`data.0.count` 从 `{"data":[{"count":42}]}` 中读取 `42`。固定读数和直接返回数字的接口无需 `field`。

字符串 `"+007.50"` 可保留正号、前导零和小数末尾的零。科学计数法按十进制展开，显示长度上限为 256 个字符。

图片名和主题名限 1 至 80 个字符，可用文字、数字、下划线和短横线。名称中不写路径或扩展名，避开 `CON` 等系统保留名。图片名须唯一，比较时忽略大小写。

## 自定义主题

每个字符对应一张完整 PNG，无需裁切或分层。替换 [zm1082/](./zm1082/) 中的同名图片可修改默认主题。自定义主题放在 `assets/<主题名>/`。

例如，使用 `blue` 主题显示 `818` 时，脚本读取 `assets/blue/1.png` 和 `assets/blue/8.png`：

```json
{
  "worldline": { "source": "1.048596" },
  "score": { "source": "818", "theme": "blue" }
}
```

数字图片命名为 `0.png` 至 `9.png`。小数点、正号和负号分别使用 `point.png`、`plus.png` 和 `minus.png`。

内置单管尺寸为 104 × 260 像素。脚本将每个字符等比缩放，居中显示在 52 × 130 像素的区域内。

## 命令行用法

`python render.py [source] [field]`

无参数时，脚本按配置批量生成图片。传入 `source` 时，脚本跳过配置，使用默认主题，只更新根目录的 [nixie.svg](./nixie.svg)。

```bash
python render.py 1.048596
python render.py "https://api.github.com/repos/AstrBotDevs/AstrBot" stargazers_count
```

`-h` 或 `--help` 显示参数说明。`python -B -m unittest` 离线运行[渲染测试](./test_render.py)和[配置测试](./test_config.py)。

## 更新机制

SVG 保存上次成功渲染的读数。访问图片不会请求数据源，也不会累计访问量。

- 同一批次对每个接口地址只发起一次请求。
- 仅在内容变化时替换图片。移除配置项不会删除已有文件。
- 取数失败或缺少素材时，脚本保留该项旧图并继续处理其他项。批次结束后返回非零退出码。

## GitHub Actions

自动更新默认关闭。仓库需启用 Actions，并允许工作流向目标分支推送。

将 [refresh.yml.example](./refresh.yml.example) 复制为 `.github/workflows/nixie.yml`，提交到默认分支。工作流与本地命令读取同一份配置。

- 定时：每 6 小时运行一次。
- 推送：`config.json`、`assets/` 或 `zm1082/` 有改动时运行。
- 手动：**Actions → 更新辉光管 → Run workflow**。

工作流只提交 `output/` 中有变化的 SVG。若部分图片生成失败，工作流仍提交成功项，运行状态为失败。

## 素材来源

内置主题由绘图模型根据 [ZM1082 实拍](https://commons.wikimedia.org/wiki/File:ZM1082_operating_animation_front_250px.gif) 转绘。Cestmir Hybl（Teslaton）已将实拍原作放入公有领域。小数点和正负号由本项目补绘，并非实物自带。

[完整字符图集](./zm1082-sheet.png) · [原尺寸示例](./zm1082-preview.png)

## 许可证

本项目的代码、文档及原创图片采用 [MIT 许可证](./LICENSE)。参考实拍仍属公有领域。
