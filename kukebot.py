import asyncio
import websockets
import json
import re
import requests
import sys
import os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from cookie_manager import CookieManager
from typing import Dict, Any, Optional
from music_api import NeteaseAPI, APIException

class KukeChatBot:
    def __init__(self, bot_key: str):
        self.bot_key = bot_key
        self.api_base_url = "https://chat-api.kuke.ink/api/v1"
        self.ws_url = f"wss://chat-api.kuke.ink/bot/ws?key={bot_key}"
        self.headers = {
            "Authorization": f"Bot {bot_key}",
            "Content-Type": "application/json"
        }
        self.netease_api = NeteaseAPI()
        self.cookie_manager = CookieManager("cookie.txt")
        self.cookies = self.cookie_manager.parse_cookies()
        print(f"📦 已加载 {len(self.cookies)} 个Cookie")

    async def connect(self):
        while True:
            try:
                async with websockets.connect(self.ws_url) as websocket:
                    print("✅ 已连接到 KukeChat WebSocket")
                    async for message in websocket:
                        await self.handle_message(message)
            except Exception as e:
                print(f"❌ 连接异常: {e}")
                await asyncio.sleep(5)

    async def handle_message(self, message: str):
        print(f"📨 收到原始消息: {message[:200]}")
        try:
            data = json.loads(message)
            event_type = data.get("type")
            print(f"📌 事件类型: {event_type}")
            
            if event_type == "bot.connection.ready":
                bot_id = data.get("data", {}).get("bot_id")
                print(f"🤖 机器人已就绪, Bot ID: {bot_id}")
                
            elif event_type == "message.created":
                await self.handle_new_message(data.get("data", {}))
                
            elif event_type == "message.interaction":
                await self.handle_interaction(data.get("data", {}))
                
            elif event_type == "message.recalled":
                print(f"📝 消息已撤回")
                
            elif event_type == "bot.installed":
                print(f"🔧 机器人已被添加到群聊")
                
            elif event_type == "bot.removed":
                print(f"🔧 机器人已被移出群聊")
                
        except json.JSONDecodeError:
            print(f"❌ 消息解析失败: {message}")
        except Exception as e:
            print(f"❌ 消息处理异常: {e}")

    async def handle_new_message(self, message_data: Dict[str, Any]):
        content = message_data.get("content", "")
        conversation_id = message_data.get("conversation_id")
        sender_id = message_data.get("sender_id")
        sender_name = message_data.get("sender_display_name", "未知用户")
        
        print(f"📩 收到消息 [{sender_name}]: {content}")
        
        if content.startswith("/"):
            await self.handle_command(content, conversation_id, sender_id)

    async def handle_command(self, command: str, conversation_id: int, sender_id: int):
        command = command.strip()
        
        # 直接搜索歌曲（/后面直接是歌曲名，如 /泡沫）
        if not command.startswith("/s"):
            keyword = command[1:].strip()  # 去掉开头的 /
            if keyword and keyword.isdigit():
                # 纯数字当做歌曲ID播放
                await self.play_music_by_id(int(keyword), conversation_id)
            elif keyword:
                # 非纯数字当做歌曲名搜索
                await self.search_music_by_name(keyword, conversation_id)
            return
        
        if command.startswith("/s"):
            song_id_str = command[2:].strip()
            if song_id_str.isdigit():
                await self.get_song_info(int(song_id_str), conversation_id)
            else:
                await self.send_message(conversation_id, "请输入有效的歌曲ID，例如：/s2714278532")
                
        elif command == "/help" or command == "/帮助":
            help_text = """🎵 音乐机器人命令：

/<歌曲名> - 直接搜索歌曲
  示例：/泡沫

/<歌曲ID> - 直接播放歌曲
  示例：/2714278532

/s<歌曲ID> - 获取歌曲信息
  示例：/s2714278532

/help - 显示此帮助信息
"""
            await self.send_message(conversation_id, help_text)
                
        else:
            await self.send_message(conversation_id, f"未知命令: {command}\n输入 /help 查看可用命令")

    async def search_music_by_name(self, keyword: str, conversation_id: int):
        try:
            print(f"🔍 搜索歌曲: {keyword}")
            results = self.netease_api.search_music(keyword, self.cookies, limit=5)
            
            if not results:
                await self.send_message(conversation_id, f"未找到歌曲: {keyword}")
                return
            
            response = f"🎵 搜索结果 \"{keyword}\"\n\n"
            for i, song in enumerate(results, 1):
                song_id = song.get("id")
                name = song.get("name", "未知")
                artists = song.get("artists", "未知")
                album = song.get("album", "未知")
                
                response += f"{i}. {name}\n   🎤 {artists}\n   💿 {album}\n   🆔 ID: {song_id}\n\n"
            
            response += "💡 提示：使用 /歌曲ID播放 <ID> 播放歌曲"
            await self.send_message(conversation_id, response)
            
        except APIException as e:
            await self.send_message(conversation_id, f"搜索失败: {str(e)}")
        except Exception as e:
            await self.send_message(conversation_id, f"搜索异常: {str(e)}")

    async def play_music_by_id(self, song_id: int, conversation_id: int):
        try:
            print(f"🎶 播放歌曲ID: {song_id}")
            
            url_info = self.netease_api.get_song_url(song_id, "lower", self.cookies)
            song_info = self.netease_api.get_song_detail(song_id)
            
            if not url_info or not url_info.get("data") or len(url_info["data"]) == 0:
                await self.send_message(conversation_id, "无法获取歌曲播放链接")
                return
            
            url_data = url_info["data"][0]
            song_data = song_info.get("songs", [{}])[0]
            
            if not url_data.get("url"):
                await self.send_message(conversation_id, "该歌曲暂无法播放（可能是版权限制）")
                return
            
            result = {
                "song_id": song_id,
                "name": song_data.get("name", "未知"),
                "artists": ", ".join(artist["name"] for artist in song_data.get("ar", [])),
                "album": song_data.get("al", {}).get("name", "未知"),
                "cover": song_data.get("al", {}).get("picUrl", ""),
                "url": url_data.get("url", ""),
                "quality": url_data.get("level", "standard"),
                "size": url_data.get("size", 0),
                "duration": song_data.get("dt", 0) // 1000
            }
            
            duration_str = self.format_duration(result["duration"])
            duration_ms = result["duration"] * 1000
            
            print(f"🎵 正在上传音频到 KukeChat...")
            # 用线程执行上传，避免阻塞事件循环
            loop = asyncio.get_event_loop()
            uploaded_url = await loop.run_in_executor(None, self._upload_voice, result["url"], duration_ms)
            
            if uploaded_url:
                response = f'<audio src="{uploaded_url}" duration_ms="{duration_ms}"/>'
            else:
                # 如果上传失败，发送文本提示
                response = f"无法播放该音频，歌曲信息：{result['name']} - {result['artists']}"
            
            await self.send_message(conversation_id, response)
            
        except APIException as e:
            await self.send_message(conversation_id, f"播放失败: {str(e)}")
        except Exception as e:
            await self.send_message(conversation_id, f"播放异常: {str(e)}")

    async def get_song_info(self, song_id: int, conversation_id: int):
        try:
            print(f"📋 获取歌曲信息: {song_id}")
            
            song_info = self.netease_api.get_song_detail(song_id)
            lyric_info = self.netease_api.get_lyric(song_id, self.cookies)
            
            if not song_info or not song_info.get("songs"):
                await self.send_message(conversation_id, "未找到歌曲信息")
                return
            
            song_data = song_info["songs"][0]
            
            result = {
                "song_id": song_id,
                "name": song_data.get("name", "未知"),
                "artists": [{"id": a["id"], "name": a["name"]} for a in song_data.get("ar", [])],
                "album": {
                    "id": song_data.get("al", {}).get("id", 0),
                    "name": song_data.get("al", {}).get("name", "未知"),
                    "cover": song_data.get("al", {}).get("picUrl", "")
                },
                "duration": song_data.get("dt", 0) // 1000,
                "popularity": song_data.get("pop", 0),
                "language": song_data.get("language", "未知"),
                "genre": song_data.get("genre", "未知"),
                "lyric": lyric_info.get("lrc", {}).get("lyric", "") if lyric_info else "",
                "tlyric": lyric_info.get("tlyric", {}).get("lyric", "") if lyric_info else ""
            }
            
            duration_str = self.format_duration(result["duration"])
            artist_names = ", ".join(a["name"] for a in result["artists"])
            
            response = f"""📋 歌曲信息
🎵 名称: {result['name']}
🎤 歌手: {artist_names}
💿 专辑: {result['album']['name']}
⏱️ 时长: {duration_str}
🔥 热度: {result['popularity']}
🌍 语言: {result['language']}
🎼 流派: {result['genre']}
🆔 歌曲ID: {song_id}"""
            
            if result["album"]["cover"]:
                response += f"\n🖼️ 封面: {result['album']['cover']}"
            
            if result["lyric"]:
                lyric_preview = result["lyric"][:200].replace("\n", " ")
                response += f"\n\n📝 歌词预览:\n{lyric_preview}..."
            
            await self.send_message(conversation_id, response)
            
        except APIException as e:
            await self.send_message(conversation_id, f"获取信息失败: {str(e)}")
        except Exception as e:
            await self.send_message(conversation_id, f"获取信息异常: {str(e)}")

    async def send_message(self, conversation_id: int, message: str):
        url = f"{self.api_base_url}/bot-api/conversations/{conversation_id}/messages"
        
        try:
            payload = {"message": message}
            response = requests.post(url, headers=self.headers, json=payload, timeout=30)
            
            if response.status_code == 200:
                print(f"📤 消息发送成功")
            else:
                print(f"📤 消息发送失败: {response.status_code}")
                
        except Exception as e:
            print(f"📤 消息发送异常: {e}")

    async def send_audio_message(self, conversation_id: int, audio_url: str, duration_ms: int):
        """发送语音消息"""
        url = f"{self.api_base_url}/bot-api/conversations/{conversation_id}/messages"
        
        try:
            message = f'<audio src="{audio_url}" duration_ms="{duration_ms}"/>'
            payload = {"message": message}
            response = requests.post(url, headers=self.headers, json=payload, timeout=30)
            
            if response.status_code == 200:
                print(f"🎵 语音消息发送成功")
            else:
                print(f"🎵 语音消息发送失败: {response.status_code}")
                return False
            return True
                
        except Exception as e:
            print(f"🎵 语音消息发送异常: {e}")
            return False

    def _upload_voice(self, audio_url: str, duration_ms: int) -> Optional[str]:
        """上传音频到 KukeChat 服务器（同步方法，在线程中运行）"""
        try:
            print(f"📤 正在下载音频: {audio_url[:50]}...")
            
            # 下载音频文件
            audio_response = requests.get(audio_url, timeout=60, stream=True)
            if audio_response.status_code != 200:
                print(f"❌ 下载音频失败: {audio_response.status_code}")
                return None
            
            # 获取文件扩展名
            content_type = audio_response.headers.get('Content-Type', '')
            if 'audio/mpeg' in content_type or '.mp3' in audio_url:
                ext = 'mp3'
            elif 'audio/flac' in content_type or '.flac' in audio_url:
                ext = 'flac'
            elif 'audio/m4a' in content_type or '.m4a' in audio_url:
                ext = 'm4a'
            else:
                ext = 'mp3'
            
            # 保存到临时文件
            import tempfile
            import os
            import subprocess
            with tempfile.NamedTemporaryFile(delete=False, suffix=f'.{ext}') as f:
                for chunk in audio_response.iter_content(chunk_size=65536):
                    f.write(chunk)
                temp_path = f.name
            
            file_size = os.path.getsize(temp_path)
            print(f"✅ 音频下载完成: {temp_path} ({file_size} bytes)")
            
            # 如果文件超过 1.8MB，压缩音频
            if file_size > 1.8 * 1024 * 1024:
                print(f"📦 文件过大，正在压缩...")
                compressed_path = temp_path + '.compressed.mp3'
                compress_result = subprocess.run(
                    ['/root/bin/ffmpeg', '-i', temp_path, '-codec:a', 'libmp3lame', '-b:a', '64k', '-y', compressed_path],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120
                )
                if compress_result.returncode == 0 and os.path.exists(compressed_path):
                    os.unlink(temp_path)
                    temp_path = compressed_path
                    file_size = os.path.getsize(temp_path)
                    print(f"✅ 压缩完成: {file_size} bytes")
                else:
                    print(f"⚠️ 压缩失败，尝试上传原文件")
            
            # 用 curl 上传，避免 requests 阻塞事件循环
            upload_url = f"{self.api_base_url}/bot-api/uploads/voice"
            print(f"📤 正在上传到 KukeChat: {file_size} 字节...")
            
            result = subprocess.run(
                ['curl', '-s', '-X', 'POST', upload_url,
                 '-H', f'Authorization: Bot {self.bot_key}',
                 '-F', f'file=@{temp_path}'],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120
            )
            
            # 删除临时文件
            os.unlink(temp_path)
            
            stdout = result.stdout.decode('utf-8', errors='replace')
            
            if result.returncode == 0:
                try:
                    data = json.loads(stdout)
                    uploaded_url = data.get('url')
                    if uploaded_url:
                        print(f"✅ 音频上传成功: {uploaded_url}")
                        return uploaded_url
                except:
                    pass
                
            stderr = result.stderr.decode('utf-8', errors='replace')
            print(f"❌ 上传失败: {stderr[:200] if stderr else stdout[:200]}")
            return None
                
        except Exception as e:
            print(f"❌ 上传异常: {e}")
            import traceback
            traceback.print_exc()
            return None

    def extract_song_id(self, url: str) -> Optional[int]:
        match = re.search(r'id=(\d+)', url)
        if match:
            return int(match.group(1))
        
        if '163cn.tv' in url:
            try:
                response = requests.get(url, allow_redirects=False, timeout=10)
                location = response.headers.get('Location', '')
                return self.extract_song_id(location)
            except:
                pass
        
        return None

    def format_duration(self, seconds: int) -> str:
        minutes = seconds // 60
        secs = seconds % 60
        return f"{minutes}:{secs:02d}"

    def get_quality_name(self, quality: str) -> str:
        quality_names = {
            'standard': '标准音质',
            'exhigh': '极高音质',
            'lossless': '无损音质',
            'hires': 'Hi-Res音质',
            'sky': '沉浸环绕声',
            'jyeffect': '高清环绕声',
            'jymaster': '超清母带',
            'dolby': '杜比全景声'
        }
        return quality_names.get(quality, quality)

    async def run(self):
        print("🚀 KukeChat 音乐机器人启动中...")
        print(f"🔑 Bot Key: {self.bot_key[:10]}...")
        await self.connect()

if __name__ == "__main__":
    import sys

    # 机器人 Key（从环境变量读取，或在此处手动填入）
    BOT_KEY = os.environ.get("KUKE_BOT_KEY", "")

    if not BOT_KEY:
        print("❌ 请设置环境变量 KUKE_BOT_KEY 或在代码中填入 Bot Key")
        sys.exit(1)

    bot = KukeChatBot(BOT_KEY)
    
    try:
        loop = asyncio.get_event_loop()
        loop.run_until_complete(bot.run())
    except KeyboardInterrupt:
        print("\n👋 机器人已停止")