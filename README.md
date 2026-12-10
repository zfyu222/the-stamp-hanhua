# The Stamp 汉化项目

## 游戏信息
- 原名：The Stamp
- 中文名：印记（汉化暂译）
- 开发与发行：Nimavoha Interactive
- 发行平台：Steam（App ID 3079840，2025 年 2 月 26 日发售）
- 本机引擎：Unity 2021.3.7f1，Windows 64 位，Mono，使用 TextMesh Pro。Steam Build ID 18229823。
- 原语言：英语。Steam 商店列出的界面、音频及字幕语言均为英语。

## 游戏简介

主人公应老友文森特之邀来到他的旧宅，在散落的文档与记忆中追查他的神秘学研究。游戏以洛夫克拉夫特式恐怖为背景，玩家通过辨识、排序和操作符号解开轻量谜题，逐渐拼出旧宅里发生的事。开发者提示游戏氛围压抑，偶有血腥画面。 [Steam 商店](https://store.steampowered.com/app/3079840/The_Stamp/)

[下载汉化补丁与玩家说明](https://github.com/zfyu222/the-stamp-hanhua/releases/)

## v1.1 排版修复

谜题提示与信件正文采用带边距的字号自适应。布局规则见 [场景排版脚本](Scripts/scene_layout.py)，从 v1.0 覆盖升级可通过 [隔离回放脚本](Scripts/verify_release_delta.py) 的 `--previous-zip` 复查。

## 开发资料

- [正式文本译文](the-stamp_text_translated.csv)、[字段映射](the-stamp_text.mapping.json)及[场景上下文](the-stamp_text.context.json)。
- [正式图片译文](the-stamp_images_text_translated.csv)、[图片区域映射](the-stamp_images_text.mapping.json)及[抽取策略](ImageText/policy.json)。
- [翻译配置](TranslateFiles/config/project-input.json)及[试译修订](TranslateFiles/config/pilot-refinements.json)。

## 构建与验证

将本仓库克隆到 [StaticHanHua 工作区](https://github.com/zfyu222/StaticHanHua) 的 `Projects/the-stamp/`，将 `Game/` 链接到自有 Steam 原版目录（Windows Build 18229823）。开发工具需要 Python 3.12、UnityPy 1.25.4、Pillow、fontTools、OpenCV、PowerShell，以及工作区的共用资源映射模块、Mono.Cecil 和 Noto Serif SC / Noto Sans SC 字体。玩家安装器采用 Windows PowerShell 与 xdelta 3.2.2。

1. 在工程根目录运行 `python Scripts/extract.py`，从原版重建单列文本、字段匹配及场景上下文。已存在源映射时，应先在独立副本提取并比较文件，保留正式译文的字段顺序与源文哈希。
2. `python Scripts/build_text.py --out Work/TextBuild` 生成 Unity 场景及字体资源，逐字段读回核对。用 [程序集回填脚本](Scripts/Patch-Literals.ps1) 把生成的 `managed-literals.json` 应用于原版 `Assembly-CSharp.dll`。
3. [导图脚本](Scripts/export_textures.py)提供图片管线所需的源图和位置。[楼层图清字脚本](Scripts/clean_floorplan.py)与 `Tools/image_text` 的分阶段工具配合；[图片回填脚本](Scripts/build_images.py)的 `--patch` 需要本机生成的视觉验收清单及合成图片。正式发行差分从玩家的原版游戏重建完整目标文件。
4. [差分构建入口](Scripts/build_release_delta.py)读取校验过的本机原件、汉化载荷及翻译验收状态。可用 [隔离回放脚本](Scripts/verify_release_delta.py)核对发行 ZIP 的校验和、安装及卸载。该检查使用玩家自有的原版资源。源码树不含原始游戏、预制游戏资源文件或本地工作流数据库，完整重建需要本地生成的字体与贴图载荷。

[发布封面来源](Dispatch/Artwork/source.json)
