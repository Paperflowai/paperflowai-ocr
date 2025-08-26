import os
import io
import re
from flask import Flask, request, jsonify
from flask_cors import CORS
from PIL import Image
import numpy as np

# Lazy-init av EasyOCR (startar först vid första OCR-anropet)
reader = None
def get_reader():
    global reader
    if reader is None:
        import easyocr
        reader = easyocr.Reader(['en'], gpu=False)  # lägg till 'sv' senare om du vill
    return reader

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": os.getenv("ALLOWED_ORIGIN", "*")}})

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/api/ocr/receipt")
def ocr_receipt():
    # Kontrollera att en fil kom med
    if 'file' not in request.files:
        return jsonify({"error": "Ingen fil mottagen. Skicka multipart/form-data med fältet 'file'."}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "Tomt filnamn."}), 400

    try:
        # Läs bilden
        img_bytes = file.read()
        image = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        np_img = np.array(image)

        # OCR
        r = get_reader()
        results = r.readtext(np_img, detail=0)  # lista av text-rader
        full_text = "\n".join(results)

        # Hjälpfunktion för att hitta belopp
        def find_amount(patterns, text):
            for p in patterns:
                m = re.search(p, text, flags=re.IGNORECASE)
                if m:
                    try:
                        val = m.group(1)
                        val = val.replace(" ", "").replace(",", ".")
                        return round(float(val), 2)
                    except:
                        pass
            return None

        total_patterns = [
            r"total\s*[:=]?\s*([0-9]+[.,][0-9]{1,2})",
            r"summa\s*[:=]?\s*([0-9]+[.,][0-9]{1,2})",
            r"att\s*betala\s*[:=]?\s*([0-9]+[.,][0-9]{1,2})",
        ]
        vat_patterns = [
            r"moms\s*[:=]?\s*([0-9]+[.,][0-9]{1,2})",
            r"vat\s*[:=]?\s*([0-9]+[.,][0-9]{1,2})",
        ]

        total = find_amount(total_patterns, full_text)
        moms = find_amount(vat_patterns, full_text)

        # Enkel gissning på leverantör (första 1–2 raderna)
        lines = [l.strip() for l in full_text.split("\n") if l.strip()]
        vendor_guess = " ".join(lines[:2])[:80] if lines else None

        return jsonify({
            "ok": True,
            "vendor_guess": vendor_guess,
            "total": total,
            "moms": moms,
            "raw_text": full_text
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    app.run(host="0.0.0.0", port=port)
