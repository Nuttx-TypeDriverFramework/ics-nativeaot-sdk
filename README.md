# NuttX .NET 10 NativeAOT SDK

[English](#english) | [中文](#中文)

---

<a id="中文"></a>
## 中文

**NuttX .NET 10 NativeAOT SDK** 是面向嵌入式 ARM Cortex-M（如 STM32H723 / STM32H743）的统一 C# NativeAOT 应用开发套件。单一版本仓库内完整包含：

- **构建脚本（`build/`）**：MSBuild `.targets`（`build/msbuild/Nuttx.NativeAot.targets`）与 CMake 链接模板；
- **打包工具（`tools/`）**：`BinMake`（V13 签名与升级包制作）、`boot-manifest` 与链接脚本生成工具；
- **交叉编译器工具链（`toolchain/`）**：与底座 ABI 严格匹配的 `.NET 10` NativeAOT ILC 编译器（`compiler/ilc.exe`）与托管 BCL（不含 `.pdb` 调试符号）；
- **板级预编译运行时（`runtimes/`）**：各受支持开发板的加密底座固件（`ics_nuttx_aot_runtime_enc.bin`）、导出符号地址表（`nuttx_symbols.ld`）、内存布局（`nativeaot-layout.json`）与 PAL 静态库（不含任何 `.elf` 文件）。

### 目录结构

```text
nuttx-nativeaot-sdk/
├── sdk.json                    # SDK 元数据与版本号
├── build/                      # MSBuild .targets 与 CMake 链接模板
├── tools/                      # BinMake 与链接辅助脚本
├── toolchain/                  # 唯一一套 .NET 10 NativeAOT ILC + BCL
└── runtimes/                   # 各开发板预编译运行时
    ├── stm32h723/
    ├── stm32h723-aot-base/
    └── stm32h743-aot-base/
```

### 环境前置要求

1. **Visual Studio 2026**（或 **.NET 10+ SDK**）
2. **基础工具**：`Git`、`CMake`、`Ninja`、`Python 3`
3. **支持 TLS 的定制版 `arm-none-eabi-gcc`**：必须在 NuttX SDK 管理器「工程与环境」中显式指定目录（或通过 `nuttx-sdk config set-arm-gcc <dir>` 写入 `%LOCALAPPDATA%\NuttxSdk\nuttx-sdk.props`），不会默认回退到系统 `PATH` 中不带 TLS 的普通 GCC。

### 安装方式

#### 方式 1：通过 NuttX SDK 管理器（推荐）
1. 打开 **NuttX SDK 管理器** → 切换到左侧 **「C# AOT SDK」** 页；
2. 点击 **「刷新」** 并选择版本在线安装，或点击 **「注册本地 SDK 目录」** 挂载已克隆的本地目录（支持完全离线使用）；
3. 在 **「工程与环境」** 页的 `ARM GCC` 行点击 **「指定目录」** 配置支持 TLS 的 `arm-none-eabi-gcc`。

#### 方式 2：命令行（CLI）
```powershell
# 注册本机 SDK 目录
nuttx-sdk aot-sdk register D:\Project\nuttx-nativeaot-sdk

# 指定支持 TLS 的定制版 ARM GCC
nuttx-sdk config set-arm-gcc D:\Tools\arm-none-eabi-gcc

# 检查环境健康状态
nuttx-sdk doctor
```

### C# 应用工程示例（`.csproj`）

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <NuttxSdkVersion>1.0.0</NuttxSdkVersion>
    <NuttxBoard>stm32h743-aot-base</NuttxBoard>
    <NuttxAotImageKind>Full</NuttxAotImageKind>
    <NuttxAotExecMode>RAM</NuttxAotExecMode>
  </PropertyGroup>

  <Import Project="$(LocalAppData)\NuttxSdk\nativeaot-sdks\$(NuttxSdkVersion)\build\msbuild\Nuttx.NativeAot.targets" />

  <ItemGroup>
    <!-- 按需引用纯 C# 外设 / UI NuGet 库 -->
    <PackageReference Include="NuttX.Typed" Version="1.0.0" />
  </ItemGroup>
</Project>
```

编译并打包出 `Full.pack.bin`：

```powershell
dotnet publish -r linux-arm -c Release -p:PublishAot=true
```

---

<a id="english"></a>
## English

**NuttX .NET 10 NativeAOT SDK** is the unified C# NativeAOT application development kit for NuttX ARM Cortex-M targets (such as STM32H723 and STM32H743). Each versioned release bundles everything required to build, link, and package pure C# embedded applications in one cohesive layout:

- **Build System (`build/`)**: MSBuild targets (`build/msbuild/Nuttx.NativeAot.targets`) and CMake link templates.
- **Packaging Tools (`tools/`)**: `BinMake` (V13 signing and firmware packaging), `boot-manifest`, and linker script generators.
- **Cross-Compiler Toolchain (`toolchain/`)**: ABI-matched `.NET 10` NativeAOT ILC compiler (`compiler/ilc.exe`) and managed BCL libraries (`.pdb` symbols stripped).
- **Prebuilt Board Runtimes (`runtimes/`)**: Encrypted base runtime firmware (`ics_nuttx_aot_runtime_enc.bin`), exported symbol table (`nuttx_symbols.ld`), memory layout (`nativeaot-layout.json`), and PAL static archives per supported board (zero `.elf` files).

### Repository Layout

```text
nuttx-nativeaot-sdk/
├── sdk.json                    # SDK metadata & version
├── build/                      # MSBuild .targets & CMake link templates
├── tools/                      # BinMake & link helper scripts
├── toolchain/                  # Single .NET 10 NativeAOT ILC + BCL
└── runtimes/                   # Prebuilt board runtimes
    ├── stm32h723/
    ├── stm32h723-aot-base/
    └── stm32h743-aot-base/
```

### Prerequisites

1. **Visual Studio 2026** (or **.NET 10+ SDK**)
2. **Host Tools**: `Git`, `CMake`, `Ninja`, `Python 3`
3. **Custom TLS-enabled `arm-none-eabi-gcc`**: Must be explicitly configured in NuttX SDK Manager (**Environment** tab) or via `nuttx-sdk config set-arm-gcc <dir>` (stored in `%LOCALAPPDATA%\NuttxSdk\nuttx-sdk.props`). The build intentionally does not fall back to an arbitrary system `PATH` GCC.

### Installation

#### Option 1: NuttX SDK Manager (Recommended)
1. Open **NuttX SDK Manager** → go to the **C# AOT SDK** tab.
2. Click **Refresh** to install from the online catalog, or click **Register Local SDK** to mount a local/offline clone.
3. Open the **Environment** tab and click **Browse** on the **ARM GCC** row to select your TLS-enabled `arm-none-eabi-gcc` directory.

#### Option 2: CLI
```powershell
# Register a local SDK directory
nuttx-sdk aot-sdk register D:\Project\nuttx-nativeaot-sdk

# Configure the custom TLS-enabled ARM GCC
nuttx-sdk config set-arm-gcc D:\Tools\arm-none-eabi-gcc

# Verify host build environment
nuttx-sdk doctor
```

### Sample C# Application `.csproj`

```xml
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net10.0</TargetFramework>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
    <NuttxSdkVersion>1.0.0</NuttxSdkVersion>
    <NuttxBoard>stm32h743-aot-base</NuttxBoard>
    <NuttxAotImageKind>Full</NuttxAotImageKind>
    <NuttxAotExecMode>RAM</NuttxAotExecMode>
  </PropertyGroup>

  <Import Project="$(LocalAppData)\NuttxSdk\nativeaot-sdks\$(NuttxSdkVersion)\build\msbuild\Nuttx.NativeAot.targets" />

  <ItemGroup>
    <!-- Add pure C# peripheral / UI NuGet libraries as needed -->
    <PackageReference Include="NuttX.Typed" Version="1.0.0" />
  </ItemGroup>
</Project>
```

Build and package `Full.pack.bin`:

```powershell
dotnet publish -r linux-arm -c Release -p:PublishAot=true
```
