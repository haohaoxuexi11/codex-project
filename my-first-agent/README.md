# 网页资料整理助手

命令行工具，使用 DeepSeek 将网页或粘贴的文字整理成中文摘要，保存到本地 Markdown 文件。

## 首次安装

在项目目录的 PowerShell 终端运行

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

如果已有可用的 .venv，直接激活即可。若默认包源连接失败，可在安装命令末尾加上 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。

## 配置密钥

复制 `.env.example` 为 `.env`，在本地编辑文件，将等号右侧换成完整的 DeepSeek API Key。不要把密钥发给别人。`.env` 已列入 `.gitignore`。如果终端已设置 `DEEPSEEK_API_KEY`，终端的值优先。

## 使用

```powershell
python .\agent.py
```

- 输入 1 总结网页。多个网址用英文逗号分隔，每次最多 10 个。程序会展示正文预览，可以继续、粘贴正文或跳过。
- 输入 2 查看最近 5 条摘要。
- 输入 3 按标题、来源或摘要关键词搜索。
- 输入 4 总结粘贴文本。输入标题后粘贴正文，另起一行输入 END。
- 输入 q 退出。

长文超过 6000 字符时，程序会询问是否分段总结并合并。每段和合并过程分别调用 API。超过 36000 字符时，程序会先提示截取范围。每次 API 调用可能产生费用。重复网址会询问是否重新总结。

## 数据文件

摘要追加到项目目录的 `summaries.md`。程序从归档中的来源网址判断是否重复。旧版的 `saved_urls.json` 可以保留，当前版本不再依赖它。

## 限制

有些网站要求登录、拒绝自动读取或依赖 JavaScript。遇到读取失败时，可以粘贴自己有权查看的正文。自动提取可能混入导航和推荐内容，请先看预览。摘要需要人工核对原文。

