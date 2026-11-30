# 三角洲：破晓防线 v5.1（一键自动拉取 HDRI + 写实骨骼战士）

## 零配置一键启动（电脑 + iPad 局域网联机）
解压后在 VS Code 终端只需运行这一行命令：
```powershell
python server.py
```
首次启动时，`server.py` 会**自动联网下载**并配置好：
1. **Poly Haven 1K 写实黄昏 HDRI 天空贴图**（`assets/hdri/desert.hdr`）→ 自动开启真实金属环境反射。
2. **Mixamo 写实骨骼动画战士模型**（`assets/characters/soldier_blue.glb` / `soldier_red.glb`）→ 自动替换蓝红双方步兵并播放真实奔跑骨骼动画。

下载完成后自动开启 `5500` 端口，电脑打开 `http://localhost:5500`，同一 Wi-Fi 的 iPad 打开终端打印的局域网地址即可直接玩！

> 如需把枪械和坦克也换成第三方写实模型，从 Sketchfab 免费下载 `.glb` 后按 `m4a1.glb` / `tank.glb` 放入 `assets/weapons/` 或 `assets/vehicles/` 刷新即可自动生效。
