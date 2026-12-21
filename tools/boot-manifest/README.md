# ICS Boot Manifest 生成工具

工具根据客户最终选择的 S19 生成固定 28 字节 `bootmanifest.bin`。它不识别 Raw/PackV13，
也不读取板级 layout JSON；S-record 中的绝对地址是唯一依据。

## 第一次使用

从 SDK 模板创建项目配置：

```powershell
dotnet build <project.csproj> -t:IcsCreateBootManifestConfig `
  -p:IcsNativeAotImageKind=UserApp
```

命令根据 `IcsNativeAotImageKind` 选择 Full 或 Split 模板，且绝不覆盖已有配置。编辑项目根目录
的 `ics.bootmanifest.json` 后，只需分别指定 UserApp配置、执行模式和 FrozenCore配置、执行模式：

```powershell
dotnet build <project.csproj> -t:IcsGenerateBootManifest `
  -c Release `
  -p:IcsNativeAotImageKind=UserApp `
  -p:IcsFrozenCoreConfiguration=Release `
  -p:IcsFrozenCoreExecutionMode=XIP `
  -p:IcsNativeAotExecutionMode=RAM
```

Target 自动定位：

```text
<project>/ics.build/ics.nativeaot.frozencore.xip/build/Release/FrozenCore.pack.s19
<project>/ics.build/ics.nativeaot.userapp.ram/build/Release/UserApp.pack.s19
```

Full 模式同样只需指定 `Full`、RAM/XIP 和 Configuration。

## 自动生成

项目根目录存在 `ics.bootmanifest.json` 时，正常 Full/UserApp NativeAOT 构建完成后自动输出：

```text
ics.build/ics.nativeaot.bootmanifest/<Configuration>/
├── bootmanifest.bin
└── bootmanifest.report.txt
```

默认启用 BinMake 时选择 `*.pack.s19`；关闭 BinMake 时选择始终生成的
`*.payload.s19`。使用以下属性可以明确选择 Raw 或 PackV13 S19：

| 属性 | 含义 |
|---|---|
| `IcsBootManifestConfig` | 配置文件路径 |
| `IcsBootManifestImage1` | Full/FrozenCore 的最终 S19 |
| `IcsBootManifestImage2` | UserApp 的最终 S19 |
| `IcsBootManifestOutputDir` | 输出目录 |
| `IcsGenerateBootManifest` | 是否在 NativeAOT 构建后自动生成 |

`IcsBootManifestImage1/2` 是高级覆盖项，仅在使用外部预编译固件或需要 Raw/PackV13 混用
时传入。例如：

```powershell
dotnet build <project.csproj> -t:IcsGenerateBootManifest `
  -c Release `
  -p:IcsNativeAotImageKind=UserApp `
  -p:IcsBootManifestImage1=<project>\ics.build\ics.nativeaot.frozencore.xip\build\Release\FrozenCore.pack.s19 `
  -p:IcsBootManifestImage2=<project>\ics.build\ics.nativeaot.userapp.ram\build\Release\UserApp.payload.s19
```

## 查看生成结果

默认解析项目输出目录中的记录，并校验 Magic、Version 和 CRC：

```powershell
dotnet build <project.csproj> -t:IcsDumpBootManifest `
  -p:Configuration=Release
```

解析指定文件：

```powershell
dotnet build <project.csproj> -t:IcsDumpBootManifest `
  -p:IcsBootManifestInput=path\to\bootmanifest.bin
```
