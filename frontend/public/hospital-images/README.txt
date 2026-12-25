MedNexora Hospital Image Directory
================================

Place verified exterior hospital photographs here using the `Image_File_Name`
from `Hospital_Image_Dataset` (for example: `H0001.jpg`, `H0002.jpg`, ..., `H0143.jpg`).

Supported extensions: `.jpg`, `.jpeg`, `.png`, `.webp`.
When a matching file exists in this folder, the backend automatically serves
`/hospital-images/<filename>` for that hospital and marks its `image_status`
as `VERIFIED_LOCAL`.
