Fist you need to install ffmpeg

Open powershell(admin)
Run the following command:
```powershell
winget install ffmpeg
```

For the PDF Compressor tab, install PyMuPDF:
```powershell
py -m pip install PyMuPDF
```

PyMuPDF is used directly by the app, so Ghostscript is not required for PDF compression.

PDF Organizer
-------------
Open the PDF Organizer tab to merge PDFs and remove pages visually. Click Add PDFs (or drop files onto the page area) to append their pages in file order. Each thumbnail shows its source filename and original page number. Click thumbnails to toggle selection, then use Delete selected, Move earlier or Move later. Double-click a page for a larger preview. Undo restores the previous add, delete or move operation. Select all and Deselect help with bulk changes.

Save merged PDF writes the remaining pages in their displayed order to a new PDF. Source PDFs cannot be overwritten. Clear starts a new assembly after confirmation. Password-protected, empty and invalid PDFs are rejected individually. Thumbnails require only PyMuPDF; Pillow is not required. Drag and drop optionally requires tkinterdnd2. Saving preserves PDF page content without rasterizing it; document-level features such as bookmarks and digital signatures are not carried over.

Install yt-dlp for the YouTube Downloader tab:
```powershell
py -m pip install yt-dlp
```

Install Pillow for thumbnail preview in Channel Playlists tab:
```powershell
py -m pip install Pillow
```

Set where the ffmpeg.exe file is with the button
C:\Users\[YourName]\AppData\Local\Microsoft\WinGet\Packages\

Press the run.vbs

OR 

Then you can run the program with the following command:
```terminal
py -m py_compile comp.py && echo "Syntax OK"
py comp.py
```

Image Compressor
---------------
Install Pillow: `py -m pip install Pillow`
Optional drag & drop: `py -m pip install tkinterdnd2`

Open the Image Compressor tab and select or drop multiple images. Compression starts automatically with the selected settings. Set the shared Output folder before adding files. Open and Download work like the MP4 tab; Download All opens the output folder. Results also appear in Queue Manager.

Inputs: JPG/JPEG, PNG, WebP, BMP, TIFF, single-frame GIF. Keep original preserves JPG/PNG/WebP format; other inputs become PNG. You can also choose JPEG, PNG or WebP output. PNG/WebP preserve transparency; JPEG uses a white background. Animated and multi-page files are rejected.

Presets: Quality (95, max 4096 px), Balanced (82, max 2560 px), Small Size (65, max 1600 px), Fast (80, max 2560 px). Dimensions retain their aspect ratio and are never enlarged. PNG uses lossless encoding; resizing can change pixels. Brutal target mode progressively lowers quality and dimensions, reporting when a requested MB size cannot be reached. Settings are captured when each image is added. Existing files are never overwritten.

Check Keep original filename on the Image Compressor tab to omit the _compressed suffix. The extension follows the selected output format. Existing names receive a numeric suffix to prevent overwriting.
