import asyncio
import os
import json
import re
import subprocess
from google import genai
import edge_tts
import qrcode
from PIL import Image

# ==========================================
# 1. الإعدادات والعميل الرسمي
# ==========================================
client = genai.Client(api_key="AQ.Ab8RN6IPT3y03BPg-U2zn20oJOfTFS3hzYQe6Ubf5byPef5VDg")
MODEL_NAME = "gemini-3.6-flash"

# رابط GitHub Pages الخاص بك للمشروع
GITHUB_PAGES_BASE = "https://fehalakhfiha-glitch.github.io/language-cards"

VOICE_MALE = "en-US-ChristopherNeural"
VOICE_FEMALE = "en-US-JennyNeural"

IMAGES_FOLDER = "Input_Images"
AUDIO_FOLDER = "Wael_Tawfiq_Audio"

# المسار المباشر لبرنامج Git على جهازك
GIT_EXE = r"C:\Program Files\Git\cmd\git.exe"

# ==========================================
# 2. استخراج البيانات من الصور (OCR)
# ==========================================
prompt_instruction = """
Analyze this conversation image. Extract the title and all dialogue lines with English text and Arabic translation.
Determine the gender (male/female) based on context/names. Default speaker A to male, B to female.
Return ONLY valid JSON matching this schema:
{
  "id": 1,
  "title": "محادثة 1 - التعارف",
  "dialogue": [
    {
      "speaker": "A",
      "gender": "male",
      "en": "Hi! What's your name?",
      "ar": "مرحبًا! ما اسمك ؟"
    }
  ]
}
"""

def extract_from_image(image_path, conv_id):
    print(f">> [OCR] Analyzing: {image_path}...")
    try:
        uploaded_file = client.files.upload(file=image_path)
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=[uploaded_file, prompt_instruction]
        )
        raw_text = response.text.strip()
        match = re.search(r'\{.*\}', raw_text, re.DOTALL)
        if match:
            data = json.loads(match.group(0))
        else:
            data = json.loads(raw_text)
            
        data["id"] = conv_id
        return data
    except Exception as e:
        print(f"[ERROR] Failed to extract from {image_path}: {e}")
        return None

# ==========================================
# 3. توليد الباركود ودمجه على الصورة الأصلية
# ==========================================
def generate_and_paste_qr(conv_id, original_image_path, output_path):
    target_url = f"{GITHUB_PAGES_BASE}/Conversation_{conv_id}/"
    
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(target_url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    
    orig_img = Image.open(original_image_path).convert("RGB")
    orig_w, orig_h = orig_img.size
    
    qr_size = int(orig_w * 0.22)
    qr_img = qr_img.resize((qr_size, qr_size))
    
    padding = 40
    new_h = orig_h + qr_size + (padding * 2)
    new_img = Image.new("RGB", (orig_w, new_h), (255, 255, 255))
    new_img.paste(orig_img, (0, 0))
    
    qr_x = (orig_w - qr_size) // 2
    qr_y = orig_h + padding
    new_img.paste(qr_img, (qr_x, qr_y))
    
    new_img.save(output_path)
    print(f"[OK] Card with QR Code saved: {output_path}")

# ==========================================
# 4. رفع الملفات أوتوماتيك باستخدام مسار Git الكامل
# ==========================================
def git_push_updates(folder_name):
    print(f">> [GIT] Pushing {folder_name} to GitHub...")
    try:
        subprocess.run([GIT_EXE, "add", "."], check=True)
        subprocess.run([GIT_EXE, "commit", "-m", f"Add {folder_name} assets and card"], check=True)
        subprocess.run([GIT_EXE, "push", "-u", "origin", "main"], check=True)
        print(f"[OK] Successfully pushed {folder_name} to GitHub!")
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Git command failed: {e}")
    except Exception as ex:
        print(f"[ERROR] Could not run git.exe: {ex}")

# ==========================================
# 5. معالجة المحادثة بالكامل
# ==========================================
async def process_conversation(image_path, conv_id):
    conv_data = extract_from_image(image_path, conv_id)
    if not conv_data:
        return
        
    folder_name = f"Conversation_{conv_id}"
    folder_path = os.path.join(AUDIO_FOLDER, folder_name)
    os.makedirs(folder_path, exist_ok=True)
    
    # حفظ JSON
    json_path = os.path.join(folder_path, "data.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(conv_data, f, ensure_ascii=False, indent=2)
        
    # توليد الكارت والباركود
    card_output_path = os.path.join(folder_path, f"Card_{conv_id}_With_QR.png")
    generate_and_paste_qr(conv_id, image_path, card_output_path)

    # توليد الصوتيات (Edge-TTS)
    files_to_merge = []
    print(f">> [TTS] Generating audio for Conversation #{conv_id}...")
    
    for i, line in enumerate(conv_data["dialogue"], start=1):
        voice = VOICE_MALE if line.get("gender") == "male" else VOICE_FEMALE
        part_path = os.path.join(folder_path, f"part_{i}.mp3")
        
        communicate = edge_tts.Communicate(line["en"] + " .", voice)
        await communicate.save(part_path)
        files_to_merge.append(part_path)
        
    full_audio_path = os.path.join(folder_path, "Full_Audio.mp3")
    with open(full_audio_path, "wb") as outfile:
        for file in files_to_merge:
            with open(file, "rb") as infile:
                outfile.write(infile.read())
                
    # رفع الملفات لجيت هب فوراً من داخل بايثون
    git_push_updates(folder_name)
    print(f"[OK] Completed all assets, QR code & GitHub sync for Conversation #{conv_id}\n")

# ==========================================
# 6. التشغيل الرئيسي
# ==========================================
async def main():
    os.makedirs(IMAGES_FOLDER, exist_ok=True)
    os.makedirs(AUDIO_FOLDER, exist_ok=True)
    
    image_files = sorted([f for f in os.listdir(IMAGES_FOLDER) if f.lower().endswith(('.png', '.jpg', '.jpeg'))])
    
    if not image_files:
        print(f"[!] No images found in '{IMAGES_FOLDER}'.")
        return

    print("=" * 45)
    print("STEP: Processing images, JSON, Audio, QR & Git Push...")
    print("=" * 45)
    
    for idx, img_name in enumerate(image_files, start=1):
        img_path = os.path.join(IMAGES_FOLDER, img_name)
        await process_conversation(img_path, idx)
            
    print("=" * 45)
    print("🎉 ALL DONE! Everything is synced to GitHub & ready.")

if __name__ == "__main__":
    asyncio.run(main())