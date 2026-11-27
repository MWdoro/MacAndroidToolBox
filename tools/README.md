# tools/

把可执行文件放在这里，应用会优先使用它们，无需安装到系统 PATH：

```
tools/adb
tools/fastboot
tools/edl
```

适用于：

- 想随 App 一起分发 platform-tools；
- 公司内网无法使用 Homebrew；
- 需要固定某个版本的 adb / fastboot。

文件需具备可执行权限：

```bash
chmod +x tools/adb tools/fastboot
```

打包成 `.app` 时，把该目录内容复制到 `macAndroidToolBox.app/Contents/Resources/tools/` 即可。
