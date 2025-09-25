"""
Explain Like Six - Streamlit Dashboard (Python)

Features:
- Search a concept and get a simple explanation (3 difficulty levels).
- Uses OpenAI if OPENAI_API_KEY is present; otherwise uses a local simplifier fallback.
- Generates a simple comic-ish image (PIL) as a visual explanation.
- Saves queries/explanations to a local SQLite DB (concept library).
- "Explain Again" regenerates an alternate explanation.
- Download explanation + image.

Run:
  1. pip install -r requirements.txt
  2. export OPENAI_API_KEY="sk-..."  (optional, on Windows use set)
  3. streamlit run app.py
"""

import os
import sqlite3
import time
from io import BytesIO
from textwrap import wrap

import streamlit as st
from PIL import Image, ImageDraw, ImageFont

# Optional OpenAI integration
try:
    import openai
except Exception:
    openai = None

# ---------- Configuration ----------
DB_PATH = "explain_like_six.db"
APP_TITLE = "Explain Like Six — Dashboard"
DEFAULT_MODEL = "gpt-3.5-turbo"  # change if you want/use other model
MAX_CHARS_EXPLANATION = 1000

# ---------- Database helpers ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        """CREATE TABLE IF NOT EXISTS library (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            explanation TEXT NOT NULL,
            image BLOB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    conn.commit()
    conn.close()

def save_to_library(topic, difficulty, explanation, image_bytes=None):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(
        "INSERT INTO library (topic, difficulty, explanation, image) VALUES (?,?,?,?)",
        (topic, difficulty, explanation, image_bytes),
    )
    conn.commit()
    conn.close()

def load_library(limit=50):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT id, topic, difficulty, explanation, image, created_at FROM library ORDER BY created_at DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows

# ---------- LLM / fallback ----------
def generate_prompt(topic: str, difficulty: str):
    """
    difficulty: '6', '16', '26' -> map to simple instructions.
    """
    if difficulty == "6":
        style = "Explain like I'm 6 years old: very simple, short sentences, playful analogies, one main metaphor, and a tiny example."
    elif difficulty == "16":
        style = "Explain like I'm 16 years old: simple but more detail and a clear example or short comparison."
    else:
        style = "Explain like I'm 26 years old: clear, concise, still friendly and non-technical, include one practical example."

    prompt = f"""
You are an assistant that must explain the concept "{topic}" using the following style:
{style}
Keep it under {MAX_CHARS_EXPLANATION} characters. Use short sentences. Use a friendly tone and at least one analogy or story sentence.
End with a 1-line summary sentence starting with 'TL;DR:'.
"""
    return prompt.strip()

def call_openai_chat(prompt: str, model=DEFAULT_MODEL, temperature=0.7):
    if openai is None:
        raise RuntimeError("openai package not installed.")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set.")
    openai.api_key = api_key
    try:
        resp = openai.ChatCompletion.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperature,
            max_tokens=400,
        )
        text = resp["choices"][0]["message"]["content"].strip()
        return text
    except Exception as e:
        # Surface error; caller will handle fallback
        raise

def local_simplifier(topic: str, difficulty: str):
    # Simple deterministic, safe fallback if no OpenAI key is provided.
    # Creates a small story + analogy based on the topic words.
    topic_short = topic.strip().capitalize()
    words = topic_short.split()
    core = words[0] if words else topic_short

    if difficulty == "6":
        analogy = f"Imagine {core} is a friendly helper toy that learns by playing with blocks."
        body = (
            f"{topic_short} is an idea that we use to {('make things work' if len(words) == 1 else 'understand how ' + ' '.join(words[1:]))}.\n"
            f"{analogy}\n"
            "It helps by doing simple steps again and again until it gets better at them.\n"
            "When unsure, it asks for more examples — just like you practicing something new."
        )
    elif difficulty == "16":
        body = (
            f"{topic_short} is a concept used to {('help do tasks' if len(words) == 1 else 'handle ' + ' '.join(words[1:]))} more easily.\n"
            "Think of it like a smart helper that learns from examples and gets better over time.\n"
            "A real-world example: learning to ride a bike by trying many times and improving."
        )
    else:
        body = (
            f"{topic_short} helps people or systems perform tasks better by following rules or patterns.\n"
            "It often uses examples to refine itself and can be checked with simple tests.\n"
            "TL;DR: a practical helper that improves with practice."
        )

    if "TL;DR:" not in body:
        body += "\nTL;DR: " + (topic_short + " is easier to understand when you break it into small steps.")
    return body

def generate_explanation(topic: str, difficulty: str, use_openai: bool):
    prompt = generate_prompt(topic, difficulty)
    if use_openai:
        try:
            return call_openai_chat(prompt)
        except Exception as e:
            st.warning(f"OpenAI call failed: {e}. Falling back to local simplifier.")
            return local_simplifier(topic, difficulty)
    else:
        return local_simplifier(topic, difficulty)

# ---------- Simple image generator (PIL) ----------
def make_comic_image(title: str, explanation: str, width=800, height=500):
    """
    Create a simple comic-like image: header bubble + wrapped text + a doodle circle.
    Returns image bytes (PNG).
    """
    # Create canvas
    img = Image.new("RGBA", (width, height), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Fonts: try to load a default TTF, fallback to PIL's default
    try:
        font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        title_font = ImageFont.truetype(font_path, 36)
        body_font = ImageFont.truetype(font_path, 20)
    except Exception:
        title_font = ImageFont.load_default()
        body_font = ImageFont.load_default()

    # Background accents
    draw.rectangle([0, 0, width, 140], fill=(255, 243, 220))
    draw.rectangle([30, 160, width - 30, height - 30], outline=(220, 220, 220), width=2)

    # Title
    draw.text((40, 30), title, font=title_font, fill=(30, 30, 30))

    # Doodle (circle + smile)
    doodle_x, doodle_y, doodle_r = width - 180, 60, 70
    draw.ellipse([doodle_x - doodle_r, doodle_y - doodle_r, doodle_x + doodle_r, doodle_y + doodle_r], fill=(255, 205, 210))
    draw.ellipse([doodle_x - 20, doodle_y - 10, doodle_x - 5, doodle_y + 5], fill=(40, 40, 40))
    draw.ellipse([doodle_x + 5, doodle_y - 10, doodle_x + 20, doodle_y + 5], fill=(40, 40, 40))
    draw.arc([doodle_x - 30, doodle_y - 10, doodle_x + 30, doodle_y + 40], start=200, end=340, fill=(40, 40, 40), width=3)

    # Body text: wrap to fit in box
    wrapped = []
    max_width_chars = 45
    for line in explanation.split("\n"):
        wrapped.extend(wrap(line, max_width_chars))

    text_x, text_y = 50, 180
    line_h = 26
    for i, line in enumerate(wrapped):
        if text_y + i * line_h > height - 60:
            # truncate with "..."
            draw.text((text_x, text_y + i * line_h), "...", font=body_font, fill=(80, 80, 80))
            break
        draw.text((text_x, text_y + i * line_h), line, font=body_font, fill=(40, 40, 40))

    # Speech bubble pointing to doodle (simple triangle)
    bubble_coords = [(doodle_x - doodle_r + 10, doodle_y + doodle_r - 10),
                     (doodle_x - doodle_r - 20, doodle_y + doodle_r + 40),
                     (doodle_x - doodle_r + 60, doodle_y + doodle_r + 10)]
    draw.polygon(bubble_coords, fill=(255, 243, 220))

    # Save to bytes
    out = BytesIO()
    img.save(out, format="PNG")
    img_bytes = out.getvalue()
    out.close()
    return img_bytes

# ---------- Streamlit UI ----------
def main():
    st.set_page_config(APP_TITLE, layout="wide")
    st.title(APP_TITLE)
    st.caption("Make complex things simple, playful and story-driven — like you're explaining to a six-year-old.")

    init_db()

    # Top controls: two-column for search + actions
    col1, col2 = st.columns([3, 1])
    with col1:
        topic = st.text_input("Type a concept (e.g., 'blockchain', 'black holes', 'inflation')", value="", key="topic_input")
    with col2:
        # Difficulty slider (radio)
        difficulty = st.radio("Style", options=["6", "16", "26"], format_func=lambda x: f"Like I'm {x}", horizontal=False)
        use_openai = st.checkbox("Use OpenAI (requires OPENAI_API_KEY)", value=False)
        if use_openai:
            if openai is None:
                st.error("OpenAI package not installed. Install openai and restart.")
        explain_btn = st.button("Explain", key="explain_btn")

    # Sidebar: library + settings
    with st.sidebar:
        st.header("Dashboard")
        st.markdown("**Concept Library** — saved explanations")
        rows = load_library(limit=30)
        if rows:
            for r in rows[:10]:
                rid, rtopic, rdiff, rexpl, rimg, rcreated = r
                rtime = rcreated
                # Compact preview
                st.markdown(f"**{rtopic}** — Like I'm {rdiff}  \n{rexpl[:90]}...")
        else:
            st.info("No saved concepts yet. Use the main search to create explanations.")

        st.markdown("---")
        st.markdown("Settings & Actions")
        if st.button("Clear library (delete DB)"):
            try:
                os.remove(DB_PATH)
                init_db()
                st.success("Library cleared.")
            except Exception as e:
                st.error(f"Error clearing DB: {e}")

        st.markdown("Developer notes:")
        st.write("- This app uses a local SQLite DB stored as `explain_like_six.db`.")
        st.write("- If you provide OPENAI_API_KEY, check 'Use OpenAI' to get richer outputs.")

    # Main flow when "Explain" is clicked or topic provided and Enter pressed
    if explain_btn or (topic and "Enter" in st.session_state.get("_streamlit_button", "")):
        # ensure topic provided
        if not topic.strip():
            st.warning("Please enter a topic to explain.")
        else:
            with st.spinner("Generating explanation..."):
                # Generate explanation
                explanation = generate_explanation(topic, difficulty, use_openai and bool(os.getenv("OPENAI_API_KEY")))
                # generate image
                try:
                    img_bytes = make_comic_image(title=f"What is {topic}?", explanation=explanation)
                except Exception as e:
                    st.warning(f"Image generation failed: {e}")
                    img_bytes = None

                # Show results
                st.subheader(f"What is {topic}? — Like I'm {difficulty}")
                st.markdown(explanation.replace("\n", "  \n"))
                if img_bytes:
                    st.image(img_bytes, use_column_width=True)

                # Buttons: Save, Explain Again, Download
                col_a, col_b, col_c = st.columns([1, 1, 1])
                with col_a:
                    if st.button("Save to Library"):
                        try:
                            save_to_library(topic, difficulty, explanation, img_bytes)
                            st.success("Saved to library.")
                        except Exception as e:
                            st.error(f"Save failed: {e}")
                with col_b:
                    if st.button("Explain Again"):
                        # regenerate explanation (slightly different)
                        alt_explanation = generate_explanation(topic + " (alternate)", difficulty, use_openai and bool(os.getenv("OPENAI_API_KEY")))
                        img_bytes = make_comic_image(title=f"What is {topic}? (Alt)", explanation=alt_explanation)
                        st.markdown("**Alternate explanation**")
                        st.markdown(alt_explanation.replace("\n", "  \n"))
                        st.image(img_bytes, use_column_width=True)
                        # option to save alt
                        if st.button("Save Alternate"):
                            save_to_library(topic, difficulty, alt_explanation, img_bytes)
                            st.success("Alternate saved.")
                with col_c:
                    # Download buttons
                    if img_bytes:
                        st.download_button("Download Image PNG", data=img_bytes, file_name=f"{topic.replace(' ','_')}.png", mime="image/png")
                    text_bytes = explanation.encode("utf-8")
                    st.download_button("Download Explanation (txt)", data=text_bytes, file_name=f"{topic.replace(' ','_')}.txt", mime="text/plain")

    # Footer: library viewer / details
    st.markdown("---")
    st.header("Saved Explanations")
    rows = load_library(limit=100)
    if not rows:
        st.info("No saved explanations yet. Save any explanation with 'Save to Library'.")
    else:
        for rid, rtopic, rdiff, rexpl, rimg, rcreated in rows:
            col_left, col_right = st.columns([3, 1])
            with col_left:
                st.markdown(f"**{rtopic}** — Like I'm {rdiff}  \n{rexpl.replace(chr(10),'  \n')}")
                st.caption(f"Saved at {rcreated}")
            with col_right:
                if rimg:
                    st.image(rimg, width=140)
                if st.button(f"Delete {rid}", key=f"del_{rid}"):
                    conn = sqlite3.connect(DB_PATH)
                    c = conn.cursor()
                    c.execute("DELETE FROM library WHERE id = ?", (rid,))
                    conn.commit()
                    conn.close()
                    st.experimental_rerun()

if __name__ == "__main__":
    main()
