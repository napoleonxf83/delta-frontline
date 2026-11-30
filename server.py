import asyncio
import base64
import hashlib
import json
import mimetypes
import shutil
import socket
import struct
import urllib.request
from pathlib import Path

PORT = 5500
ROOT = Path(__file__).parent.resolve()
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
clients = set()


def fetch_bytes(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (DeltaFrontlineLoader/1.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_polyhaven_gltf(slug: str, dest_dir: Path, label: str) -> bool:
    """Safely download a CC0 Poly Haven 1K glTF model + its textures/bin via official API."""
    model_file = dest_dir / "model.gltf"
    if model_file.is_file() and model_file.stat().st_size > 1000:
        print(f"  [已就绪] {label} -> {model_file.relative_to(ROOT)}")
        return True
    try:
        meta = json.loads(fetch_bytes(f"https://api.polyhaven.com/files/{slug}").decode("utf-8"))
        gltf_info = meta.get("gltf", {}).get("1k", {}).get("gltf")
        if not gltf_info or "url" not in gltf_info:
            return False
        dest_dir.mkdir(parents=True, exist_ok=True)
        print(f"  [自动下载中] {label} (Poly Haven: {slug}) ...")
        model_file.write_bytes(fetch_bytes(gltf_info["url"]))
        # Download included .bin and texture files with strict path containment check
        for rel_inc, inc_obj in (gltf_info.get("include") or {}).items():
            inc_url = inc_obj.get("url") if isinstance(inc_obj, dict) else None
            if not inc_url:
                continue
            target = (dest_dir / rel_inc).resolve()
            if not str(target).startswith(str(dest_dir.resolve())):
                continue  # security: block path traversal
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file():
                target.write_bytes(fetch_bytes(inc_url))
        print(f"  [下载完成] {label}")
        return True
    except Exception as exc:
        print(f"  [跳过] {label} ({slug}): {exc}")
        return False


def pick_polyhaven_slugs(category: str, limit: int = 4):
    try:
        data = json.loads(fetch_bytes(f"https://api.polyhaven.com/assets?t=models&c={category}", timeout=15).decode("utf-8"))
        return list(data.keys())[:limit]
    except Exception:
        return []


def ensure_all_assets():
    print("=" * 60)
    print("[全场景资产同步] 正在清理旧版异常杂项模型并检查 HDRI 与写实战士...")
    for stale in ["assets/props", "assets/weapons/m4a1", "assets/weapons/sr25", "assets/weapons/m249", "assets/weapons/at4", "assets/vehicles/tank", "assets/vehicles/ifv"]:
        sp = ROOT / stale
        if sp.is_dir(): shutil.rmtree(sp, ignore_errors=True)
    # 1. HDRI Sky & Metallic Reflection
    hdri_dest = ROOT / "assets/hdri/desert.hdr"
    hdri_dest.parent.mkdir(parents=True, exist_ok=True)
    if not (hdri_dest.is_file() and hdri_dest.stat().st_size > 10000):
        for url in [
            "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/industrial_sunset_puresky_1k.hdr",
            "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/sunset_jhbcentral_1k.hdr",
        ]:
            try:
                print("  [自动下载中] Poly Haven 1K 写实黄昏 HDRI...")
                hdri_dest.write_bytes(fetch_bytes(url))
                print("  [下载完成] assets/hdri/desert.hdr")
                break
            except Exception:
                pass
    else:
        print("  [已就绪] HDRI 天空贴图 -> assets/hdri/desert.hdr")

    # 2. Mixamo Animated Soldiers (Blue & Red)
    for fname, label in [("soldier_blue.glb", "蓝方写实骨骼战士"), ("soldier_red.glb", "红方写实骨骼战士")]:
        dest = ROOT / "assets/characters" / fname
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not (dest.is_file() and dest.stat().st_size > 10000):
            try:
                print(f"  [自动下载中] {label}...")
                dest.write_bytes(fetch_bytes("https://threejs.org/examples/models/gltf/Soldier.glb"))
                print(f"  [下载完成] assets/characters/{fname}")
            except Exception as exc:
                print(f"  [跳过] {label}: {exc}")
        else:
            print(f"  [已就绪] {label} -> assets/characters/{fname}")

    # 保留原版高清现代战术枪械与坦克/战车造型，避免第三方非军事杂项模型错位或穿模
    print("  [已就绪] 现代战术枪械 (M4A1/SR-25/M249/AT4) 与坦克/战车采用原版防穿模高清 PBR 造型")
    print("[全场景资产同步] 检查完毕，正在启动游戏服务器...")
    print("=" * 60)


def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def encode_ws_frame(text: str) -> bytes:
    data = text.encode("utf-8")
    n = len(data)
    if n < 126:
        header = bytes([0x81, n])
    elif n < 65536:
        header = struct.pack("!BBH", 0x81, 126, n)
    else:
        header = struct.pack("!BBQ", 0x81, 127, n)
    return header + data


async def read_ws_frame(reader: asyncio.StreamReader):
    hdr = await reader.readexactly(2)
    opcode = hdr[0] & 0x0F
    masked = (hdr[1] & 0x80) != 0
    length = hdr[1] & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    mask = await reader.readexactly(4) if masked else b""
    payload = await reader.readexactly(length)
    if masked:
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    return opcode, payload


async def broadcast(sender_writer, message: str):
    frame = encode_ws_frame(message)
    dead = []
    for w in list(clients):
        if w is sender_writer:
            continue
        try:
            w.write(frame)
            await w.drain()
        except Exception:
            dead.append(w)
    for w in dead:
        clients.discard(w)


async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
    except Exception:
        writer.close()
        return

    lines = raw.decode("utf-8", errors="ignore").split("\r\n")
    if not lines:
        writer.close()
        return
    parts = lines[0].split(" ")
    if len(parts) < 2:
        writer.close()
        return
    method = parts[0].upper()
    path = parts[1].split("?")[0]
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    if path == "/ws" and headers.get("upgrade", "").lower() == "websocket":
        key = headers.get("sec-websocket-key", "")
        accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
        resp = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        )
        writer.write(resp.encode())
        await writer.drain()
        clients.add(writer)
        try:
            while True:
                opcode, payload = await read_ws_frame(reader)
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    writer.write(bytes([0x8A, 0]))
                    await writer.drain()
                elif opcode == 0x1:
                    await broadcast(writer, payload.decode("utf-8", errors="ignore"))
        except Exception:
            pass
        finally:
            clients.discard(writer)
            try:
                writer.close()
            except Exception:
                pass
        return

    if path == "/":
        path = "/index.html"
    file_path = (ROOT / path.lstrip("/")).resolve()
    if not str(file_path).startswith(str(ROOT)) or not file_path.is_file():
        writer.write(b"HTTP/1.1 404 Not Found\r\nContent-Length: 9\r\n\r\nNot Found")
        await writer.drain()
        writer.close()
        return

    content_len = file_path.stat().st_size
    body = b"" if method == "HEAD" else file_path.read_bytes()
    ext = file_path.suffix.lstrip(".").lower()
    ctype = {
        "glb": "model/gltf-binary",
        "gltf": "model/gltf+json",
        "bin": "application/octet-stream",
        "hdr": "application/octet-stream",
    }.get(ext) or mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
        ctype += "; charset=utf-8"
    resp = (
        f"HTTP/1.1 200 OK\r\n"
        f"Content-Type: {ctype}\r\n"
        f"Content-Length: {content_len}\r\n"
        f"Cache-Control: no-cache\r\n\r\n"
    ).encode() + body
    writer.write(resp)
    await writer.drain()
    writer.close()


async def main():
    ensure_all_assets()
    ip = get_lan_ip()
    server = await asyncio.start_server(handle_client, "0.0.0.0", PORT)
    print(f" 电脑本机打开:  http://localhost:{PORT}")
    print(f" iPad/队友打开: http://{ip}:{PORT}")
    print("=" * 60)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n服务器已关闭。")
