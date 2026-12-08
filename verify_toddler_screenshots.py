#!/usr/bin/env python3
"""Verify toddler screenshots have proper bottom margin."""
from PIL import Image
import sys

BACKGROUND = (255, 246, 234)
THRESHOLD = 40  # Summed RGB difference threshold
X_START = 300
X_END = 980
Y_START = 744
Y_END = 799

def check_screenshot(filename):
    """Check if screenshot has content below Y_START."""
    img = Image.open(filename)
    pixels = img.load()
    width, height = img.size
    
    if height != 800:
        print(f"⚠️  {filename}: height {height} (expected 800)")
        return False
    
    # Find last row with non-background content in the range
    last_content_row = None
    for y in range(Y_END, Y_START - 1, -1):
        for x in range(X_START, min(X_END + 1, width)):
            pixel = pixels[x, y]
            # Calculate summed RGB difference
            diff = sum(abs(pixel[i] - BACKGROUND[i]) for i in range(3))
            if diff > THRESHOLD:
                last_content_row = y
                break
        if last_content_row is not None:
            break
    
    if last_content_row is None:
        print(f"✓ {filename}: none (no content in rows {Y_START}-{Y_END})")
        return True
    else:
        print(f"⚠️  {filename}: {last_content_row} (content found, should be none)")
        return False

if __name__ == "__main__":
    screenshots = [
        "/opt/cursor/artifacts/toddler-beginner.png",
        "/opt/cursor/artifacts/toddler-medium.png",
        "/opt/cursor/artifacts/toddler-advanced.png",
    ]
    
    all_pass = True
    for filename in screenshots:
        try:
            if not check_screenshot(filename):
                all_pass = False
        except Exception as e:
            print(f"⚠️  {filename}: error: {e}")
            all_pass = False
    
    sys.exit(0 if all_pass else 1)
