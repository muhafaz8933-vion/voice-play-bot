import os
import re
import yt_dlp
import requests
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from dotenv import load_dotenv
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

app = Application.builder().token(BOT_TOKEN).build()
os.makedirs("downloads", exist_ok=True)

def clean_title(title):
    """Bersihin judul dari (Official Video), [HQ], dll"""
    # Hapus (kata dalam kurung)
    title = re.sub(r'\([^)]*\)', '', title)
    # Hapus [kata dalam kurung siku]
    title = re.sub(r'\[[^\]]*\]', '', title)
    # Hapus "- Official Video", "- Official Music Video", dll
    title = re.sub(r'[-–]\s*(Official|Music|Video|Audio|Lyric|HD|HQ|4K|VEVO|Remastered|Live|Cover|Tribute)', '', title, flags=re.IGNORECASE)
    # Hapus kata-kata umum di judul video
    title = re.sub(r'\b(Official|Music|Video|Audio|Lyric|HD|HQ|4K|VEVO|Remastered|Live|Cover|Tribute)\b', '', title, flags=re.IGNORECASE)
    # Bersihin spasi ganda
    title = re.sub(r'\s+', ' ', title)
    title = title.strip()
    
    # Kalo judulnya kepanjangan, potong
    if len(title) > 40:
        title = title[:37] + '...'
    
    return title

def get_thumbnail(url):
    """Ambil thumbnail dari YouTube"""
    try:
        ydl_opts = {'quiet': True, 'extract_flat': True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            thumbnails = info.get('thumbnails', [])
            if thumbnails:
                return thumbnails[-1]['url']
    except:
        pass
    return None

def add_cover_mp3(mp3_path, cover_url, title, artist):
    """Tempelin cover ke MP3"""
    try:
        response = requests.get(cover_url, timeout=10)
        if response.status_code == 200:
            cover_data = response.content
            
            audio = MP3(mp3_path, ID3=ID3)
            try:
                audio.add_tags()
            except:
                pass
            
            if "APIC" in audio:
                del audio["APIC"]
            
            audio["APIC"] = APIC(
                encoding=3,
                mime='image/jpeg',
                type=3,
                desc='Cover',
                data=cover_data
            )
            
            # Judul BERSIH, Artis di bawah
            audio["TIT2"] = TIT2(encoding=3, text=title)
            audio["TPE1"] = TPE1(encoding=3, text=artist)  # Ini yang muncul di "Artis"
            audio["TALB"] = TALB(encoding=3, text="YouTube Music")
            
            audio.save()
            return True
    except Exception as e:
        print(f"Cover error: {e}")
    return False

def download_youtube_audio(url):
    """Download audio dari YouTube"""
    ydl_opts = {
        'format': 'bestaudio/best',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '128',
        }],
        'outtmpl': 'downloads/%(title)s.%(ext)s',
        'quiet': True,
        'ignoreerrors': True,
        'no_warnings': True,
        'extract_flat': False,
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                return None, None
            
            base_path = ydl.prepare_filename(info).rsplit('.', 1)[0]
            mp3_path = base_path + '.mp3'
            
            if not os.path.exists(mp3_path):
                for f in os.listdir('downloads'):
                    if f.endswith('.mp3') and base_path.split('/')[-1] in f:
                        mp3_path = os.path.join('downloads', f)
                        break
            
            # Ambil judul asli & uploader
            raw_title = info.get('title', 'Unknown')
            artist = info.get('uploader', 'Unknown')
            
            # Bersihin judul
            clean_title_text = clean_title(raw_title)
            
            # Kalo judul hasil bersihin kosong, pake judul asli
            if not clean_title_text:
                clean_title_text = raw_title[:40]
            
            return mp3_path, {'title': clean_title_text, 'artist': artist, 'duration': info.get('duration', 0)}
    except Exception as e:
        print(f"Download error: {e}")
        return None, None

async def handle_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    url = update.message.text
    msg = await update.message.reply_text("⬇️ **Mengunduh...**\nTunggu 10-20 detik", parse_mode='Markdown')
    
    mp3_path, meta = download_youtube_audio(url)
    
    if mp3_path and os.path.exists(mp3_path):
        try:
            cover_url = get_thumbnail(url)
            
            if cover_url:
                await msg.edit_text("🖼️ Menambahkan cover & membersihkan judul...")
                add_cover_mp3(mp3_path, cover_url, meta['title'], meta['artist'])
            
            await msg.edit_text("📤 Mengirim MP3...")
            with open(mp3_path, 'rb') as audio:
                await update.message.reply_audio(
                    audio,
                    title=meta['title'],      # Judul BERSIH (tanpa (Official Video))
                    performer=meta['artist'], # Artis di bawah judul
                    duration=meta['duration']
                )
            
            os.remove(mp3_path)
            await msg.edit_text("✅ **Selesai!** 🎵", parse_mode='Markdown')
            
        except Exception as e:
            await msg.edit_text(f"❌ Error: {str(e)[:80]}")
    else:
        await msg.edit_text("❌ Gagal download! Cek link-nya.")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎵 **Music Downloader Bot**\n\n"
        "Kirim link YouTube, bot akan:\n"
        "✅ Download MP3\n"
        "✅ Bersihkan judul (hapus Official Video dll)\n"
        "✅ Tambah cover lagu\n"
        "✅ Kirim ke kamu\n\n"
        "Contoh:\n"
        "`https://youtu.be/xnP7qKxwzjq`"
    )

app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_link))

print("🔥 BOT SIAP! (Judul Bersih + Cover)")
app.run_polling()
