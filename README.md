# ICS .NET 10 NativeAOT SDK

[English](#english) | [中文](#中文)

---

<a id="中文"></a>
## 中文

**ICS .NET 10 NativeAOT SDK** 是面向嵌入式 ARM Cortex-M（如 STM32H723 / STM32H743）的统一 C# NativeAOT 应用开发套件。单一版本仓库内完整包含：

- **构建脚本（`build/`）**：MSBuild `.targets`（`build/msbuild/ICS.NativeAot.targets`）与 CMake 链接模板；
- **打包工具（`tools/`）**：`BinMake`（V13 签名与升级包制作）、`boot-manifest` 与链接脚本生成工具；
- **交叉编译器工具链（`toolchain/`）**：与底座 ABI 严格匹配的 `.NET 10` NativeAOT ILC 编译器（`compiler/ilc.exe`）与托管 BCL（不含 `.pdb` 调试符号）；
- **板级预编译运行时（`runtimes/`）**：各受支持开发板的加密底座固件（`ics_nuttx_aot_runtime_enc.bin`）、导出符号地址表（`nuttx_symbols.ld`）、板级清单与内存布局（`module.icsmod`，`kind: "runtime-board"`）与 PAL 静态库（不含任何 `.elf` 文件）。

### 目录结构

```text
ics-nativeaot-sdk/
├── package.icspkg              # 仓库包索引（统一注册 SDK 与参考板级底座）
├── module.icsmod               # SDK 模块清单（kind: "nativeaot-sdk"）
├── build/                      # MSBuild .targets 与 CMake 链接模板
├── tools/                      # BinMake 与链接辅助脚本
├── toolchain/                  # 唯一一套 .NET 10 NativeAOT ILC + BCL
└── runtimes/                   # 各开发板预编译运行时（各自提供 module.icsmod）
    ├── stm32h723-aot-base/
    └── stm32h743-aot-base/
```

### 环境前置要求

1. **Visual Studio 2026**（或 **.NET 10+ SDK**）
2. **基础工具**：`Git`、`CMake`、`Ninja`、`Python 3`
3. **支持 TLS 的定制版 `arm-none-eabi-gcc`**：必须在 **ICS 嵌入式工作台 (ICS Embedded Studio)**「工程与环境」中显式指定目录（或通过 `ics-studio config set-arm-gcc <dir>` 写入 `%LOCALAPPDATA%\IcsStudio\ics-studio.props`），不会默认回退到系统 `PATH` 中不带 TLS 的普通 GCC。

### 安装方式

#### 方式 1：通过 ICS 嵌入式工作台（推荐）
1. 打开 **ICS 嵌入式工作台** → 在 **「在线目录」** 安装 `ics-nativeaot-sdk`，或在 **「已安装模块」** 点击注册本地目录挂载已克隆的仓库（一次同步注册 `ICS.NativeAot.Sdk` 与全部内置 `runtime-board` 板级底座，支持完全离线使用）；
2. 在 **「工程与环境」** 页的 `ARM GCC` 行点击 **「指定目录」** 配置支持 TLS 的 `arm-none-eabi-gcc`。

#### 方式 2：命令行（CLI）
```powershell
# 注册本机 SDK 与内置板级底座仓库（读取 package.icspkg）
ics-studio register D:\Project\ics-nativeaot-sdk

# 指定支持 TLS 的定制版 ARM GCC
ics-studio config set-arm-gcc D:\Tools\arm-none-eabi-gcc

# 检查环境健康状态
ics-studio doctor
```

### C# 应用工程示例（`.csproj`）

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <IcsNativeAotImageKind>Full</IcsNativeAotImageKind>
    <IcsNativeAotExecutionMode>RAM</IcsNativeAotExecutionMode>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="ICS.NativeAot.Sdk" Version="1.0.0" />
    <PackageReference Include="ICS.Board.stm32h743-aot-base" Version="1.0.0" />
    <!-- 按需引用纯 C# 外设 / UI NuGet 库 -->
    <PackageReference Include="NuttX.Typed" Version="1.0.0" />
  </ItemGroup>
</Project>
```

编译并打包出 `Full.pack.bin`：

```powershell
dotnet publish -r linux-arm -c Release -p:PublishAot=true
```

### 混合 C# + C 静态库（`.a`）

支持在 C# NativeAOT 应用中静态链接自定义 ARM Cortex-M C 静态库（`.a`），并通过 `DirectPInvoke` 直接静态调用 C 函数（支持完整 DWARF 源码级混调）：

```powershell
# 使用 CLI 创建 ABI 对齐的独立 C 静态库工程
ics-studio new --c-static-lib --name MyNativeLib --out ..\MyNativeLib
```

在 C# 应用的 `.csproj` 中声明 `<IcsNativeStaticLib>`（设置 `DirectPInvoke` 后会自动注入 `<DirectPInvoke>`，无需重复配置；按需可加 `WholeArchive="true"`）：

```xml
<ItemGroup>
  <IcsNativeStaticLib Include="..\MyNativeLib\build\libmy_native.a" DirectPInvoke="my_native" />
</ItemGroup>
```

---

<a id="english"></a>
## English

**ICS .NET 10 NativeAOT SDK** is the unified C# NativeAOT application development kit for ICS embedded ARM Cortex-M targets (such as STM32H723 and STM32H743). Each versioned release bundles everything required to build, link, and package pure C# embedded applications in one cohesive layout:

- **Build System (`build/`)**: MSBuild targets (`build/msbuild/ICS.NativeAot.targets`) and CMake link templates.
- **Packaging Tools (`tools/`)**: `BinMake` (V13 signing and firmware packaging), `boot-manifest`, and linker script generators.
- **Cross-Compiler Toolchain (`toolchain/`)**: ABI-matched `.NET 10` NativeAOT ILC compiler (`compiler/ilc.exe`) and managed BCL libraries (`.pdb` symbols stripped).
- **Prebuilt Board Runtimes (`runtimes/`)**: Encrypted base runtime firmware (`ics_nuttx_aot_runtime_enc.bin`), exported symbol table (`nuttx_symbols.ld`), board manifest and memory layout (`module.icsmod`, `kind: "runtime-board"`), and PAL static archives per supported board (zero `.elf` files).

### Repository Layout

```text
ics-nativeaot-sdk/
├── package.icspkg              # Package index registering the SDK & reference runtime boards
├── module.icsmod               # SDK module manifest (kind: "nativeaot-sdk")
├── build/                      # MSBuild .targets & CMake link templates
├── tools/                      # BinMake & link helper scripts
├── toolchain/                  # Single .NET 10 NativeAOT ILC + BCL
└── runtimes/                   # Prebuilt board runtimes (each with module.icsmod)
    ├── stm32h723-aot-base/
    └── stm32h743-aot-base/
```

### Prerequisites

1. **Visual Studio 2026** (or **.NET 10+ SDK**)
2. **Host Tools**: `Git`, `CMake`, `Ninja`, `Python 3`
3. **Custom TLS-enabled `arm-none-eabi-gcc`**: Must be explicitly configured in **ICS Embedded Studio** (**Environment** tab) or via `ics-studio config set-arm-gcc <dir>` (stored in `%LOCALAPPDATA%\IcsStudio\ics-studio.props`). The build intentionally does not fall back to an arbitrary system `PATH` GCC.

### Installation

#### Option 1: ICS Embedded Studio (Recommended)
1. Open **ICS Embedded Studio** → install `ics-nativeaot-sdk` from the **Catalog** tab, or register a local/offline clone in **Installed Modules** (registers `ICS.NativeAot.Sdk` and all bundled `runtime-board` packages together).
2. Open the **Environment** tab and click **Browse** on the **ARM GCC** row to select your TLS-enabled `arm-none-eabi-gcc` directory.

#### Option 2: CLI
```powershell
# Register a local SDK & runtime boards repository (reads package.icspkg)
ics-studio register D:\Project\ics-nativeaot-sdk

# Configure the custom TLS-enabled ARM GCC
ics-studio config set-arm-gcc D:\Tools\arm-none-eabi-gcc

# Verify host build environment
ics-studio doctor
```

### Sample C# Application `.csproj`

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <IcsNativeAotImageKind>Full</IcsNativeAotImageKind>
    <IcsNativeAotExecutionMode>RAM</IcsNativeAotExecutionMode>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="ICS.NativeAot.Sdk" Version="1.0.0" />
    <PackageReference Include="ICS.Board.stm32h743-aot-base" Version="1.0.0" />
    <!-- Optional pure C# NuGet libraries -->
    <PackageReference Include="NuttX.Typed" Version="1.0.0" />
  </ItemGroup>
</Project>
```

Build and package `Full.pack.bin`:

```powershell
dotnet publish -r linux-arm -c Release -p:PublishAot=true
```

### Mixed C# + C Static Library (`.a`)

Link custom ARM Cortex-M C static libraries (`.a`) directly into your C# NativeAOT firmware image with zero-overhead `DirectPInvoke` calls and full DWARF mixed-language debugging:

```powershell
# Scaffold an ABI-aligned standalone C static library project
ics-studio new --c-static-lib --name MyNativeLib --out ..\MyNativeLib
```

Reference the compiled archive in your C# `.csproj` via `<IcsNativeStaticLib>` (`DirectPInvoke` is automatically forwarded to ILC; optionally set `WholeArchive="true"` to retain all object members):

```xml
<ItemGroup>
  <IcsNativeStaticLib Include="..\MyNativeLib\build\libmy_native.a" DirectPInvoke="my_native" />
</ItemGroup>
```
