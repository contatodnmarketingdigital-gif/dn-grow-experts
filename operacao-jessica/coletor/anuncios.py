# Anúncios da Jéssica (Meta) por dia, com imagem, link para ver o anúncio e status de campanha (criado em 29/11/2026).
# Grava site/anuncios.json (lido pela aba Criativos e Campanhas). As imagens vão embutidas (base64, 320 px) porque a página
# do Artifact não carrega imagem de fora, e o link da imagem do Meta expira.
import json, os, io, re, base64, urllib.request, urllib.parse, datetime as dt
from coletar import env, CONTAS, INICIO, HOJE, funil_da_campanha, funil_do_conjunto, AQUI, SITE
V = "https://graph.facebook.com/v21.0"
TOK = env("META_ACCESS_TOKEN_JESSICA")
def get(path, p=None):
    p = dict(p or {}); p["access_token"] = TOK
    u = path if path.startswith("http") else f"{V}/{path}?{urllib.parse.urlencode(p)}"
    return json.load(urllib.request.urlopen(u, timeout=120))
def pag(path, p):
    d = get(path, p); out = d.get("data", [])
    while d.get("paging", {}).get("next"): d = get(d["paging"]["next"]); out += d.get("data", [])
    return out
def destino(cr):
    """Página para onde o anúncio leva (sem https e sem parâmetros) e a utm_campaign (17/12/2026: funis por página)."""
    oss = cr.get("object_story_spec") or {}
    ld, vd = oss.get("link_data") or {}, oss.get("video_data") or {}
    url = ld.get("link") or ((vd.get("call_to_action") or {}).get("value") or {}).get("link") or \
          next((u.get("website_url") for u in (cr.get("asset_feed_spec") or {}).get("link_urls", []) if u.get("website_url")), "") or \
          ((ld.get("call_to_action") or {}).get("value") or {}).get("link") or ""
    tags = urllib.parse.parse_qs(cr.get("url_tags") or (url.split("?", 1)[1] if "?" in url else ""))
    dest = re.sub(r"^https?://(www\.)?", "", url.split("?")[0]).rstrip("/")
    return {"dest": dest, "utm": (tags.get("utm_campaign") or [""])[0]}
def act(l, t): return sum(float(x["value"]) for x in (l or []) if x["action_type"] == t)
def thumb(url):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=60).read())).convert("RGB"); im.thumbnail((320, 400))
        b = io.BytesIO(); im.save(b, "JPEG", quality=68, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    except Exception: return None

linhas, ads, camps, adsets = [], {}, {}, {}
for conta, ap in CONTAS.items():
    for c in pag(f"act_{conta}/campaigns", {"limit": 500, "fields": "id,name,effective_status,daily_budget,lifetime_budget,start_time,stop_time"}):
        camps[c["id"]] = {"id": c["id"], "nome": c["name"], "status": c.get("effective_status"), "conta": ap, "f": funil_da_campanha(c["name"]),
                          "orc": round(float(c.get("daily_budget") or 0) / 100, 2), "inicio": (c.get("start_time") or "")[:10]}
    for s in pag(f"act_{conta}/adsets", {"limit": 500, "fields": "id,campaign_id,effective_status,daily_budget"}):
        adsets[s["id"]] = s
    rows = pag(f"act_{conta}/insights", {"level": "ad", "time_increment": 1, "limit": 500,
        "time_range": json.dumps({"since": INICIO, "until": HOJE.isoformat()}),
        "fields": "ad_id,ad_name,adset_id,adset_name,campaign_id,campaign_name,spend,impressions,inline_link_clicks,actions,action_values,conversions,conversion_values"})
    # assinatura vem em conversions (01/12/2026): compras = compra + assinatura
    for r in rows:
        if float(r["spend"]) <= 0: continue
        a = r.get("actions")
        linhas.append({"d": r["date_start"], "ad": r["ad_id"], "camp": r["campaign_id"], "gasto": round(float(r["spend"]), 2),
            "imp": int(r.get("impressions", 0)), "cliques": int(r.get("inline_link_clicks", 0) or 0), "v3": int(act(a, "video_view")),
            "lpv": int(act(a, "landing_page_view")), "ic": int(act(a, "initiate_checkout")), "compras": int(act(a, "purchase") + act(r.get("conversions"), "subscribe_total")),
            "valor": round(act(r.get("action_values"), "purchase") + act(r.get("conversion_values"), "subscribe_total"), 2),
            "assin": int(act(r.get("conversions"), "subscribe_total")), "leads": int(act(a, "lead"))})
        if r["ad_id"] not in ads: ads[r["ad_id"]] = {"id": r["ad_id"], "nome": r["ad_name"].strip(), "conjunto": r.get("adset_name"), "camp": r["campaign_id"], "conta": ap, "f": funil_do_conjunto(r["campaign_name"], r.get("adset_name", ""))}
    ids = [i for i, x in ads.items() if x["conta"] == ap]
    for i in range(0, len(ids), 50):
        for x in pag(f"act_{conta}/ads", {"limit": 100, "filtering": json.dumps([{"field": "id", "operator": "IN", "value": ids[i:i + 50]}]),
                "fields": "id,created_time,effective_status,preview_shareable_link,creative.thumbnail_width(600).thumbnail_height(600){thumbnail_url,image_url,video_id,instagram_permalink_url,object_type,url_tags,object_story_spec,asset_feed_spec}"}):
            cr = x.get("creative") or {}
            ads[x["id"]].update(criado=(x.get("created_time") or "")[:10], **destino(cr))
            ads[x["id"]].update(status=x.get("effective_status"), video=bool(cr.get("video_id")) or cr.get("object_type") == "VIDEO",
                link=cr.get("instagram_permalink_url") or x.get("preview_shareable_link"), _img=cr.get("thumbnail_url") or cr.get("image_url"))
# imagem: uma por nome de criativo (o mesmo vídeo roda em vários conjuntos)
cache = {}
for a in ads.values():
    u = a.pop("_img", None); chave = re.sub(r"^\[[AB]\]\s*", "", a["nome"]).strip()
    if chave not in cache: cache[chave] = thumb(u) if u else None
    a["img"] = chave
out = {"camps": list(camps.values()), "ads": list(ads.values()), "linhas": linhas, "imgs": cache}
json.dump(out, open(os.path.join(SITE, "anuncios.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(len(camps), "campanhas ·", len(ads), "anúncios ·", len(linhas), "linhas ·", sum(1 for v in cache.values() if v), "imagens ·",
      round(os.path.getsize(os.path.join(SITE, "anuncios.json")) / 1024), "KB")
