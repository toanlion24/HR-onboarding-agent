# Báo cáo LaTeX — dùng với Overleaf

1. Overleaf → New Project → Upload Project → chọn `bao_cao_overleaf.zip`.
2. Menu → Compiler: **XeLaTeX** (file `latexmkrc` cũng đặt sẵn XeLaTeX). Main document: `main.tex`.
3. Logo trường: tải ảnh logo vào thư mục `figures/` với tên `logo_huce.png`
   (hoặc `.jpg`, `.pdf`). Khi chưa có file, bìa hiển thị khung giữ chỗ.

Biên dịch tại máy: `latexmk -xelatex main.tex`
