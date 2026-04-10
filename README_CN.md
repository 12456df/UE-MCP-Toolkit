# UE Asset Toolkit — 中文文档

[![Tests](https://github.com/bradenleague/UE-Agent-Asset-Toolkit/actions/workflows/test.yml/badge.svg)](https://github.com/bradenleague/UE-Agent-Asset-Toolkit/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> 一个 MCP 服务器，让 AI 编码助手**无需启动虚幻编辑器**即可检索、查看 Unreal Engine 资产。直接解析 `.uasset` 二进制文件，构建搜索索引，并通过 MCP 协议对外暴露 `unreal_search` 和 `inspect_asset` 两个工具。

### 实际效果（以 Lyra Starter Game 为例）

<p>
  <a href="docs/images/hud-architecture.png"><img src="docs/images/hud-architecture.png" width="49%" alt="HUD 架构分析"></a>
  <a href="docs/images/widget-hierarchy.png"><img src="docs/images/widget-hierarchy.png" width="49%" alt="Widget 层级树"></a>
</p>
<p>
  <a href="docs/images/cpp-blueprint-mapping.png"><img src="docs/images/cpp-blueprint-mapping.png" width="49%" alt="C++ 与蓝图映射"></a>
  <a href="docs/images/gameplay-messages.png"><img src="docs/images/gameplay-messages.png" width="49%" alt="Gameplay Message 子系统"></a>
</p>

---

## 目录

- [系统要求](#系统要求)
- [安装](#安装)
- [快速开始](#快速开始)
- [MCP 客户端配置](#mcp-客户端配置)
- [多项目自动切换](#多项目自动切换)
- [MCP 工具详解](#mcp-工具详解)
  - [unreal_search](#unreal_search)
  - [inspect_asset](#inspect_asset)
- [索引管理](#索引管理)
  - [基本用法](#基本用法)
  - [索引策略](#索引策略)
  - [增量索引与强制重建](#增量索引与强制重建)
  - [C++ 源码索引](#c-源码索引)
  - [向量嵌入（可选）](#向量嵌入可选)
- [CLI 完整参考](#cli-完整参考)
  - [子命令](#子命令)
  - [索引参数](#索引参数)
- [配置文件详解](#配置文件详解)
  - [config.json](#configjson)
  - [环境变量](#环境变量)
- [项目 Profile 系统](#项目-profile-系统)
- [架构概览](#架构概览)
  - [整体流程](#整体流程)
  - [C# AssetParser](#c-assetparser)
  - [知识库存储](#知识库存储)
  - [搜索管线](#搜索管线)
- [已知限制](#已知限制)
- [开发与贡献](#开发与贡献)
- [许可证](#许可证)

---

## 系统要求

| 依赖 | 最低版本 | 说明 |
|------|----------|------|
| **.NET SDK** | 8.0+ | 用于构建 C# 资产解析器 |
| **Python** | 3.10+ | 主要运行时 |
| **MCP 客户端** | — | 如 Cursor、Claude Desktop、Claude Code 等 |

### 可选依赖

| 依赖 | 用途 |
|------|------|
| `sentence-transformers` + `numpy` | 向量嵌入搜索（语义检索增强） |
| `psutil` | 索引期间内存监控 |
| `pytest` + `pytest-cov` | 运行测试 |

---

## 安装

### 1. 克隆仓库

```bash
git clone --recursive https://github.com/bradenleague/UE-Agent-Asset-Toolkit
cd UE-Agent-Asset-Toolkit
```

> `--recursive` 会一并拉取 UAssetAPI 子模块（约 70MB）。

### 2. 创建虚拟环境并安装

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -e .
```

安装完成后你将获得两个 CLI 入口：

| 命令 | 用途 |
|------|------|
| `unreal-agent-toolkit` | 工程管理、索引构建、状态查询 |
| `unreal-agent-mcp` | 启动 MCP 服务器 |

### 3.（可选）安装向量嵌入支持

```bash
pip install -e ".[embeddings]"
```

### 4.（可选）安装开发依赖

```bash
pip install -e ".[dev]"
```

---

## 快速开始

```bash
# 1. 构建 C# 解析器 + 配置你的工程
python setup.py "C:\Users\你的用户名\Documents\Unreal Projects\MyGame\MyGame.uproject"

# 2. 构建搜索索引
unreal-agent-toolkit

# 3. 配置 MCP 客户端（见下节）
```

`setup.py` 会自动完成以下工作：
- 初始化 Git 子模块
- 构建 UAssetAPI 类库
- 构建 AssetParser 可执行文件
- 安装 Python 依赖
- 注册你的 `.uproject` 到 `config.json`

加上 `--index` 参数可合并步骤 1 和 2：

```bash
python setup.py "路径/MyGame.uproject" --index
```

---

## MCP 客户端配置

### Cursor

在 `~/.cursor/mcp.json`（全局）或项目目录 `.cursor/mcp.json`（工程级）中添加：

```json
{
  "mcpServers": {
    "unreal": {
      "command": "unreal-agent-mcp"
    }
  }
}
```

如果你没有执行 `pip install -e .`，需要使用完整路径：

```json
{
  "mcpServers": {
    "unreal": {
      "command": "C:\\路径\\UE-Agent-Asset-Toolkit\\.venv\\Scripts\\python.exe",
      "args": ["-m", "unreal_agent.mcp_server"]
    }
  }
}
```

### Claude Desktop / Claude Code

```json
{
  "mcpServers": {
    "unreal": {
      "command": "unreal-agent-mcp"
    }
  }
}
```

配置完成后重启 MCP 客户端，即可通过 AI 助手使用 `unreal_search` 和 `inspect_asset`。

---

## 多项目自动切换

默认情况下，每次切换工程都需要修改 `config.json` 中的 `active_project`。开启**自动发现**后，工具包会根据 MCP 进程的工作目录自动找到对应的 `.uproject`，无需手动切换。

### 开启方法

在 `unreal_agent/config.json` 的 `tools` 中设置：

```json
{
  "tools": {
    "auto_discover_uproject": true,
    "auto_discover_max_parents": 8
  }
}
```

### 工作原理

1. MCP 进程启动时，其 cwd 通常是 Cursor/编辑器当前打开的**工作区根目录**
2. 工具包从 cwd **向上最多 8 层**查找 `.uproject` 文件
3. 若找到的工程已在 `projects` 中登记，沿用其 `engine_path`
4. 若未登记，自动探测引擎路径
5. `get_active_project_name()` 返回发现的工程名（小写），数据库也按此名选择

### 注册多个工程

```bash
unreal-agent-toolkit add "C:\...\RobotGame\RobotGame.uproject"
unreal-agent-toolkit add "C:\...\PlatformGame\PlatformGame.uproject"
unreal-agent-toolkit list
```

每个工程拥有**独立的 SQLite 索引库**：`unreal_agent/data/<工程名>.db`

### 手动切换（不使用自动发现时）

```bash
unreal-agent-toolkit use robotgame
```

### 环境变量覆盖（优先级最高）

| 变量 | 说明 |
|------|------|
| `UNREAL_AGENT_UPROJECT` | 直接指定 `.uproject` 文件的绝对路径 |
| `UNREAL_AGENT_PROJECT_ROOT` | 指定工程根目录，自动选择其中的 `.uproject` |

---

## MCP 工具详解

### `unreal_search`

搜索虚幻工程中的蓝图、Widget、材质、DataTable、C++ 类等资产。

#### 参数

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `query` | string | 是 | — | 搜索关键词、资产名称或自然语言问句 |
| `search_type` | string | 否 | `"auto"` | 搜索模式（见下表） |
| `asset_types` | string[] | 否 | — | 按类型过滤，如 `["Blueprint", "WidgetBlueprint"]` |
| `limit` | integer | 否 | `20` | 最大返回结果数 |

#### 搜索模式

| 模式 | 说明 | 示例查询 |
|------|------|----------|
| `auto` | 自动判断最佳模式（推荐） | 任意查询 |
| `name` | 精确/前缀名称匹配 | `"BP_Player"`、`"WBP_"` |
| `semantic` | 语义/全文搜索 | `"player health widget"` |
| `refs` | 查找引用/被引用关系 | `"where is BP_Enemy used"` |
| `trace` | 系统追踪（依赖链） | `"how does the damage system work"` |
| `tags` | GameplayTag 搜索 | `"tag:Ability.Melee.*"` |
| `inherits` | 继承关系搜索 | `"inherits from LyraGameplayAbility"` |

#### `auto` 模式的自动分类规则

- 包含 `inherits from` / `subclasses of` → `inherits`
- 包含 `where ... used` / `placed` → `refs`
- 以 `/Game/` 开头或 UE 命名前缀（`BP_`、`WBP_`…） → `name`
- GameplayTag 形态（如 `Ability.Melee.Slash`） → `tags`
- 其他 → `semantic`

#### 示例

```
# 精确名称搜索
unreal_search("BP_PlayerCharacter")

# 语义搜索
unreal_search("处理玩家受伤的逻辑")

# 查找引用
unreal_search("where is DT_WeaponData used", search_type="refs")

# 查找子类
unreal_search("inherits from Character", search_type="inherits")

# 按类型过滤
unreal_search("player", asset_types=["Blueprint"])
```

---

### `inspect_asset`

获取单个资产的详细结构化数据。

#### 参数

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `path_or_query` | string | 是 | — | 资产路径（如 `/Game/Blueprints/BP_Player`）或搜索词 |
| `fuzzy` | boolean | 否 | `false` | 为 `true` 时先搜索再检查最匹配项 |
| `detail` | string | 否 | — | `"graph"` 或 `"graph-summary"`（仅蓝图） |

#### 返回数据按资产类型不同

**Blueprint（蓝图）**：

```xml
<blueprint>
  <name>BP_Player</name>
  <parent>Character</parent>
  <components>
    <component type="CameraComponent">PlayerCamera</component>
  </components>
  <events>
    <event>ReceiveBeginPlay</event>
  </events>
  <functions>
    <function name="TakeDamage" flags="Callable,Event">
      <calls>ApplyDamage, UpdateHealthUI, CheckDeath</calls>
    </function>
  </functions>
  <variables>
    <variable type="Float">Health</variable>
  </variables>
</blueprint>
```

**WidgetBlueprint（UI 控件蓝图）**：

```xml
<widget-blueprint>
  <summary widget-count="8" />
  <hierarchy>
    <widget name="Overlay_0" type="Overlay">
      <widget name="Button_Start" type="Button" />
      <widget name="Text_Title" type="TextBlock" text="Main Menu" />
    </widget>
  </hierarchy>
</widget-blueprint>
```

**Material / MaterialInstance（材质）**：

```xml
<material-instance>
  <name>MI_Character</name>
  <parent>M_Character_Base</parent>
  <domain>Surface</domain>
  <blend-mode>Opaque</blend-mode>
  <parameters>
    <scalar name="Roughness" value="0.5" />
    <vector name="BaseColor" rgba="1,0.8,0.6,1" />
    <texture name="DiffuseMap" ref="T_Character_D" />
  </parameters>
</material-instance>
```

**DataTable（数据表）**：

```xml
<datatable>
  <row-struct>FWeaponData</row-struct>
  <row-count>15</row-count>
  <columns>
    <column name="Damage" type="Float" />
    <column name="FireRate" type="Float" />
  </columns>
  <rows>
    <row key="Pistol" Damage="25" FireRate="0.3" />
    <row key="Rifle" Damage="35" FireRate="0.1" />
  </rows>
</datatable>
```

#### `detail` 参数（仅蓝图）

| 值 | 说明 |
|----|------|
| `"graph"` | 返回完整的 K2 节点连线图（紧凑 XML），包含节点引脚、函数标志、委托绑定等 |
| `"graph-summary"` | 返回轻量 JSON 元数据：成员列表、函数签名、委托，不含完整图 |

#### Blueprint XML 增强

当检查蓝图时，MCP 服务器会自动从 `<parent>` 和 `<component type="...">` 中提取 C++ 类名，查询 `cpp_class_index`，并在结果末尾附加 `<cpp-sources>` 块，标明对应的 C++ 源文件路径。

---

## 索引管理

### 基本用法

```bash
# 完整索引（默认 hybrid 策略）
unreal-agent-toolkit

# 仅索引高价值类型（更快）
unreal-agent-toolkit --profile quick

# 包含插件内容
unreal-agent-toolkit --plugins

# 仅索引指定子目录
unreal-agent-toolkit --path UI

# 查看索引状态
unreal-agent-toolkit --status
```

### 索引策略

工具包使用**两档索引策略**：

| 策略 | 处理方式 | 覆盖类型 |
|------|----------|----------|
| **Semantic（语义）** | 完整解析 + 结构化文本 + 可选向量 | Blueprint、WidgetBlueprint、Material、DataTable、DataAsset、GameFeatureData 等 |
| **Lightweight（轻量）** | 仅路径 + 名称 + 类型 + 引用列表 | Texture、Mesh、Animation、OFPA 等 |

#### `--profile` 选项

| 值 | 行为 |
|----|------|
| `hybrid`（默认） | 完整两档索引：先快速分类（`batch-fast`），再轻量引用（`batch-refs`），最后各语义类型深度解析 |
| `quick` | 仅语义索引高价值类型，速度快 |

#### `--profile quick` 的内置类型表

| `--quick-profile` 值 | 包含的类型 |
|----------------------|-----------|
| `default` | WidgetBlueprint、DataTable、MaterialInstance |
| `analysis` | 以上 + Blueprint、DataAsset、Material、MaterialFunction |

### 增量索引与强制重建

- 默认增量索引：通过资产指纹判断是否需要重新解析
- `--force`：忽略指纹，强制重新索引所有资产
- `--rebuild-fts`：仅重建 FTS5 全文搜索索引（修复损坏）

### C++ 源码索引

```bash
unreal-agent-toolkit --source
```

扫描工程的 Source 目录，提取 `UCLASS`、`UFUNCTION`、`UPROPERTY` 等宏定义，填充 `cpp_class_index` 表。用于在 `inspect_asset` 返回蓝图时关联 C++ 源文件路径。

### 向量嵌入（可选）

```bash
# 安装嵌入依赖
pip install -e ".[embeddings]"

# 索引时生成向量
unreal-agent-toolkit --embed

# 单独回填向量（已有索引时）
python -m unreal_agent.tools --backfill-embeddings
```

使用 `all-MiniLM-L6-v2` 模型生成向量嵌入，增强语义搜索质量。可通过 `UNREAL_MCP_ENABLE_EMBEDDINGS=0` 在 MCP 运行时禁用向量加载。

---

## CLI 完整参考

### 子命令

```bash
# 注册新工程
unreal-agent-toolkit add "路径/MyGame.uproject" [--name 自定义名称]

# 切换活动工程
unreal-agent-toolkit use <工程名>

# 列出所有注册工程及索引状态
unreal-agent-toolkit list
```

### 索引参数

| 参数 | 说明 |
|------|------|
| `--profile hybrid\|quick` | 索引策略（默认 `hybrid`） |
| `--plugins` | 包含 `Plugins/*/Content` 目录 |
| `--embed` | 生成向量嵌入 |
| `--path <虚拟路径>` | 仅索引指定子目录（如 `UI` → `Content/UI/`） |
| `--force` | 忽略指纹强制重索引 |
| `--source` | 仅扫描 C++ 源码 |
| `--status` | 显示索引统计信息 |
| `--dry-run` | 仅分类统计，不写入真实索引 |
| `--rebuild-fts` | 重建 FTS5 索引 |
| `--project <名称>` | 临时切换活动工程 |
| `--batch-size <数字>` | 批处理大小（默认 500，范围 1–2000） |
| `--max-assets <数字>` | 限制处理资产数量 |
| `--non-recursive` | 不递归扫描子目录 |
| `--no-ofpa` | 排除 `__ExternalActors__` / `__ExternalObjects__` |
| `--parser-parallelism <数字>` | C# 解析器并行度 |
| `--batch-timeout <秒>` | 批处理超时 |
| `--asset-timeout <秒>` | 单资产超时 |
| `--log-file <路径>` | 进度日志文件 |
| `--save` | 将本次参数保存到 `config.json` 的 `index_options` |
| `--types <类型列表>` | `quick` 模式下自定义类型（逗号分隔） |
| `--quick-profile default\|analysis` | `quick` 模式内置类型表 |
| `--timing` | 显示分阶段计时 |
| `--max-batch-memory <MB>` | 批处理内存上限 |

---

## 配置文件详解

### config.json

位于 `unreal_agent/config.json`，由 `setup.py` 或 `add` 命令自动创建。

```json
{
  "active_project": "robotgame",
  "projects": {
    "robotgame": {
      "project_path": "C:\\...\\RobotGame\\RobotGame.uproject",
      "engine_path": "D:\\UE_5.7\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe",
      "profile": null,
      "index_options": {
        "include_plugins": true,
        "batch_size": 500,
        "exclude_paths": ["__ExternalActors__", "__ExternalObjects__"]
      }
    },
    "platformgame": {
      "project_path": "C:\\...\\PlatformGame\\PlatformGame.uproject",
      "engine_path": "D:\\UE_5.7\\Engine\\Binaries\\Win64\\UnrealEditor-Cmd.exe"
    }
  },
  "tools": {
    "timeout_seconds": 120,
    "default_asset_path": "/Game",
    "auto_discover_uproject": true,
    "auto_discover_max_parents": 8
  }
}
```

#### 字段说明

| 字段 | 说明 |
|------|------|
| `active_project` | 默认活动工程名（小写） |
| `projects.<name>.project_path` | `.uproject` 文件绝对路径 |
| `projects.<name>.engine_path` | `UnrealEditor-Cmd.exe` 路径（可选，自动探测） |
| `projects.<name>.profile` | 工程 Profile 名称（如 `"lyra"`，详见 Profile 章节） |
| `projects.<name>.index_options` | 持久化的索引参数（由 `--save` 写入） |
| `tools.auto_discover_uproject` | 启用 cwd 自动发现 `.uproject` |
| `tools.auto_discover_max_parents` | 向上搜索的最大目录层数 |
| `tools.timeout_seconds` | C# 解析器超时秒数 |

### 环境变量

#### 工程发现

| 变量 | 说明 |
|------|------|
| `UNREAL_AGENT_UPROJECT` | 直接指向 `.uproject` 绝对路径（优先级最高） |
| `UNREAL_AGENT_PROJECT_ROOT` | 指向工程根目录 |

#### 调试

| 变量 | 说明 |
|------|------|
| `UE_AGENT_DEBUG` | `1` 启用调试日志 |
| `UNREAL_MCP_DEBUG` | `1` 启用 MCP 服务器调试日志到 stderr |

#### 索引相关

| 变量 | 说明 |
|------|------|
| `UE_INDEX_BATCH_SIZE` | 默认批大小 |
| `UE_INDEX_BATCH_TIMEOUT` | 批处理超时（默认 600 秒） |
| `UE_INDEX_ASSET_TIMEOUT` | 单资产超时（默认 60 秒） |
| `UE_INDEX_TIMING` | `1` 启用分阶段计时输出 |
| `UE_INDEX_MAX_BATCH_MEMORY` | 批处理内存上限（MB） |
| `UE_ASSETPARSER_MAX_PARALLELISM` | C# 解析器并行度 |
| `UNREAL_MCP_ENABLE_EMBEDDINGS` | `0` / `false` 可在 MCP 运行时禁用向量加载 |

---

## 项目 Profile 系统

Profile 用于定义项目特定的资产类型映射、命名约定和提取规则，使索引器与 MCP 保持项目无关性。

### 文件位置

```
unreal_agent/profiles/
├── _defaults.json    # 引擎默认规则（所有项目共享）
├── lyra.json         # Lyra 项目的特定规则
└── .resolved/        # 索引时自动生成，传给 C# 解析器
```

### 配置方法

在 `config.json` 的工程条目中设置 `"profile"` 字段：

```json
{
  "projects": {
    "lyragame": {
      "project_path": "...",
      "profile": "lyra"
    }
  }
}
```

### Profile 字段

| 字段 | 说明 |
|------|------|
| `export_class_reclassify` | 导出类名 → 资产类型映射（如自定义 DataAsset 子类） |
| `name_prefixes` | 命名前缀 → 类型（如 `"GA_"` → `"GameplayAbility"`） |
| `semantic_types` | 额外需要完整语义索引的类型列表 |
| `game_feature_types` | 游戏特性相关类型 |
| `blueprint_parent_redirects` | 蓝图父类 → 游戏特性处理器的路由 |
| `data_asset_extractors` | 带自定义提取器的 DataAsset 类名 |
| `deep_ref_export_classes` / `deep_ref_candidates` | 深层引用展开 |
| `widget_rank_terms` / `widget_fallback_patterns` | Widget 追踪排序与回退匹配 |

### 合并规则

- `_defaults.json` 与命名 Profile 深度合并
- 字典类型：overlay 优先
- 列表类型：拼接并去重

---

## 架构概览

### 整体流程

```
MCP 客户端（Cursor / Claude Desktop / Claude Code）
        │
        ▼
   MCP Server（Python，stdio 传输）
   ├── unreal_search  ──→  SQLite FTS5 索引 + 可选向量搜索
   └── inspect_asset  ──→  C# AssetParser  ──→  .uasset 二进制文件
```

### C# AssetParser

基于 [UAssetAPI](https://github.com/atenfyr/UAssetAPI) 构建，**直接读取** `.uasset` 文件，无需虚幻编辑器。

#### 单文件命令

| 命令 | 说明 |
|------|------|
| `summary` | 快速资产类型检测 |
| `inspect` | 导出所有属性 |
| `blueprint` | 蓝图分析（函数、变量、类层级） |
| `widgets` | Widget 树提取 |
| `material` | 材质参数 |
| `datatable` | DataTable 行数据 |
| `graph-plus-json` | 蓝图图表（富 XML） |
| `graph-summary-json` | 蓝图图表摘要（轻量 JSON） |

#### 批量命令（索引用）

| 命令 | 说明 |
|------|------|
| `batch-fast` | 快速头部分类 |
| `batch-refs` | 轻量引用提取 |
| `batch-blueprint` | 批量蓝图解析 |
| `batch-widget` | 批量 Widget 解析 |
| `batch-material` | 批量材质解析 |
| `batch-datatable` | 批量 DataTable 解析 |

所有输出格式为 **XML**，便于 LLM 高效解析。

#### 引擎版本

默认 UE5_7，可通过 `--version` 覆盖（支持 UE4_0 至 UE5_7）。

### 知识库存储

使用 **SQLite** 作为存储后端，每个工程一个独立的 `.db` 文件。

| 表 | 用途 |
|----|------|
| `docs` | 文档元数据与文本 |
| `docs_fts` | FTS5 全文搜索虚拟表 |
| `docs_embeddings` | 向量嵌入（可选） |
| `edges` | 引用关系图 |
| `lightweight_assets` | 轻量资产（路径、类型、引用） |
| `cpp_class_index` | C++ 类索引 |

### 搜索管线

```
查询输入
    │
    ▼
auto 分类器（_classify_query）
    │
    ├──→ name：精确/前缀匹配 + lightweight LIKE
    ├──→ semantic：HybridRetriever（FTS + 可选向量）
    ├──→ refs：路径解析 → find_assets_referencing
    ├──→ trace：build_asset_system_trace（依赖链）
    ├──→ tags：GameplayTag 匹配
    └──→ inherits：find_children_of（父类/子类）
    │
    ▼
重排序 + 分数归一化 → 结构化结果
```

---

## 已知限制

- **只读** — 不能修改资产
- **UE 版本覆盖** — 主要针对 UE 5.x 测试；更新版本可能有未支持的格式
- **类型检测** — 默认依赖命名约定（`BP_`、`WBP_`、`DT_` 等）；项目特定类型需创建 Profile
- **文件锁定** — 虚幻编辑器打开时会锁定 `.uasset` 文件；可关闭编辑器或复制文件后检查
- **向量搜索** — 需额外安装 `sentence-transformers`，首次加载模型较慢

---

## 开发与贡献

### 开发环境

```bash
git clone --recursive https://github.com/bradenleague/UE-Agent-Asset-Toolkit
cd UE-Agent-Asset-Toolkit
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
pip install -e ".[dev]"
```

### 构建 C# 解析器

```bash
dotnet build UAssetAPI/UAssetAPI.sln -c Release
dotnet build AssetParser/AssetParser.csproj -c Release
```

或使用 `setup.py` 自动完成。

### 运行测试

```bash
pytest tests/ -v
```

### PR 流程

1. Fork 仓库并创建功能分支
2. 运行 `pytest tests/ -v` 确保测试通过
3. 向 `main` 分支提交 PR

---

## 许可证

- **AssetParser / unreal_agent**：[MIT](LICENSE)
- **UAssetAPI**：见 [UAssetAPI/LICENSE](UAssetAPI/LICENSE)
