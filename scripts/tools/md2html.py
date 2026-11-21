import html, re, sys, os

src, out = sys.argv[1], sys.argv[2]
stem = os.path.splitext(os.path.basename(src))[0]
blocks = [b.strip("\n") for b in open(src, encoding="utf-8").read().split("\n\n") if b.strip()]


def inl(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(s, quote=False))


H, T = [], []
for b in blocks:
    lines = b.split("\n")
    if all(l.startswith("- ") for l in lines):
        H.append("<ul>" + "".join(f"<li>{inl(l[2:])}</li>" for l in lines) + "</ul>")
        T += ["• " + l[2:].replace("**", "") for l in lines]
    elif all(re.match(r"\d+\. ", l) for l in lines):
        H.append("<ol>" + "".join(f"<li>{inl(l.split('. ', 1)[1])}</li>" for l in lines) + "</ol>")
        T += [l.replace("**", "") for l in lines]
    else:
        H.append(f"<p>{inl(b)}</p>")
        T.append(b.replace("**", ""))
    T.append("")

frag = "\n".join(H)
with open(os.path.join(out, stem + ".html"), "w", encoding="utf-8") as f:
    f.write('<!DOCTYPE html><html><head><meta charset="utf-8"><title>Mô tả đề tài</title></head>'
            '<body style="font-family:Arial;max-width:900px;margin:auto">' + frag + "</body></html>")
with open(os.path.join(out, stem + ".txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(T))

# CF_HTML cho clipboard Windows, offset tính theo byte UTF-8
pre = '<html><head><meta charset="utf-8"></head><body><!--StartFragment-->'
post = "<!--EndFragment--></body></html>"
hdr = "Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\nStartFragment:{:010d}\r\nEndFragment:{:010d}\r\n"
hl = len(hdr.format(0, 0, 0, 0).encode())
fb, pb, qb = frag.encode(), pre.encode(), post.encode()
sf = hl + len(pb)
ef = sf + len(fb)
with open(os.path.join(out, stem + "_cf.bin"), "wb") as f:
    f.write(hdr.format(hl, ef + len(qb), sf, ef).encode() + pb + fb + qb)
print("words:", len(" ".join(T).split()), "blocks:", len(blocks))
