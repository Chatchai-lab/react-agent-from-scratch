import os

# src.config bricht beim Import ohne Key ab. Die Tests nutzen nie die echte API,
# ein Platzhalter reicht (ein echter Key aus .env wird nicht überschrieben).
os.environ.setdefault("GEMINI_API_KEY", "test-key")
