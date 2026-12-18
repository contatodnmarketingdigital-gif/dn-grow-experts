# Coletor do relatório diário da operação Jéssica (criado em 29/11/2026).
# Junta Meta Ads (API), quiz (API da Netlify) e Greenn (arquivo greenn_dias mais recente, lido no navegador)
# e grava site/dados.json, que a página relatorio.html lê. Uso: py -3 -I coletar.py
# Desde 16/12/2026: as vendas depois da última leitura da Greenn vêm do webhook novo (conta da Jéssica, loja greenn-dn)
# e a aba Rastreamento vem do /api/relatorio do receptor. Na nuvem (GitHub, NUVEM=1, SITE_DIR=pasta do site) roda
# de hora em hora e reaproveita do dados.json anterior o que só se lê no computador (leitura da Greenn e orgânico).
import json, os, re, glob, subprocess, urllib.request, urllib.parse, datetime as dt
from collections import defaultdict
AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)  # pasta trafego
INICIO = "2026-10-15"
HOJE = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).date()
NUVEM = os.environ.get("NUVEM") == "1"
SITE = os.environ.get("SITE_DIR") or os.path.join(AQUI, "site")
RECEPTOR = "https://jessica-vendas-greenn.netlify.app/api"
WEBHOOK_DESDE = "2026-12-15"     # webhook novo ligado em 13/12 à noite: a partir de 15/12 ele cobre o dia inteiro
RASTREIO_DESDE = "2026-12-14"    # visitas e webhook começaram em 13/12 à noite: 14/12 é o primeiro dia inteiro
CONTAS = {"8272834789473557": "05", "1290507711934184": "04", "832832578998695": "03", "1735276733963110": "02"}
CONFIG = {"metas": {  # 17/12/2026: a projeção mandada à Jéssica no relatório de novembro (PDF de 09/12, página 6): investimento × retorno
              "fonte": "Projeção de dezembro mandada à Jéssica no relatório de novembro (09/12)",
              "lista": [{"nome": "Mínimo para a meta (Jéssica com R$ 10 mil limpos)", "bruto": 41288, "vendas": 104, "invest": 15909, "ger": 13976, "lucro_jess": 10043},
                        {"nome": "R$ 16 mil no Gerenciador", "bruto": 47243, "vendas": 119, "invest": 18213, "ger": 16000, "lucro_jess": 11832},
                        {"nome": "Escala: 10 vendas por dia", "bruto": 125055, "vendas": 315, "invest": 47559, "ger": 41780, "lucro_jess": 35664}],
              "lucro_jessica": 10000, "obs": "Custo por venda de R$ 150 com imposto, gestão R$ 4 mil, plano anual R$ 397, R$ 30/dia no perfil."},
          "imposto": 0.06, "parte_dn": 0.40, "cpa_meta": 150, "vendas_dia_meta": 10,
          "obs": "Bruto = preço da oferta. Líquido = depois da taxa da Greenn (o líquido da DN é 40% dele). Imposto 6% sobre o bruto (Simples, faixa 1)."}

def env(n):
    v = os.environ.get(n)
    if v or os.name != "nt": return v
    return subprocess.run(["powershell", "-NoProfile", "-Command", f"[Environment]::GetEnvironmentVariable('{n}','User')"], capture_output=True, text=True).stdout.strip()

def funil_da_campanha(nome):
    n = nome.upper()
    if "METEÓRICO" in n or "METEORICO" in n or "BLACK" in n: return "black"
    if "DESAFIO" in n: return "desafio"  # Desafio 7 Dias (dezembro/2026)
    if "QUIZ" in n: return "quiz"
    if "DISTRIBUI" in n: return "distribuicao"
    if "VENDAS" in n: return "pagina"
    return "outros"

def funil_do_conjunto(camp, conj):
    # campanha de teste "página x quiz" (ex.: TESTE CAMPEÕES, 04/12/2026): cada conjunto vai para o próprio funil
    n, c = camp.upper(), (conj or "").upper()
    if "QUIZ" in n and ("PÁGINA" in c or "PAGINA" in c) and "QUIZ" not in c: return "pagina"
    if "QUIZ" in c: return "quiz"
    return funil_da_campanha(camp)

def meta():
    tok = env("META_ACCESS_TOKEN_JESSICA")
    linhas, alertas = [], []
    for conta, apelido in CONTAS.items():
        def get(path, p):
            p["access_token"] = tok
            return json.load(urllib.request.urlopen("https://graph.facebook.com/v21.0/" + path + "?" + urllib.parse.urlencode(p), timeout=90))
        try:
            info = get(f"act_{conta}", {"fields": "name,account_status"})
            if info.get("account_status") != 1: alertas.append(f"Conta {info.get('name')}: status {info.get('account_status')} (pagamento pendente ou bloqueio)")
        except Exception as e: alertas.append(f"Conta {apelido}: erro ao ler ({e})")
        url = f"act_{conta}/insights"
        p = {"level": "adset", "time_increment": 1, "limit": 500,
             "fields": "campaign_id,campaign_name,adset_name,spend,impressions,inline_link_clicks,actions,action_values,conversions,conversion_values",
             "time_range": json.dumps({"since": INICIO, "until": HOJE.isoformat()})}
        try: r = get(url, p)
        except Exception as e: alertas.append(f"Conta {apelido}: erro nos insights ({e})"); continue
        while True:
            for x in r.get("data", []):
                ac = {a["action_type"]: float(a["value"]) for a in x.get("actions", [])}
                av = {a["action_type"]: float(a["value"]) for a in x.get("action_values", [])}
                # Assinatura (Subscribe) vem no campo conversions, não em actions (01/12/2026). A Greenn manda Subscribe no produto de assinatura (198650) e Purchase no pagamento único.
                cv = {a["action_type"]: float(a["value"]) for a in x.get("conversions", [])}
                cvv = {a["action_type"]: float(a["value"]) for a in x.get("conversion_values", [])}
                linhas.append({"d": x["date_start"], "c": x["campaign_name"], "f": funil_do_conjunto(x["campaign_name"], x.get("adset_name", "")), "conta": apelido,
                    "gasto": round(float(x["spend"]), 2), "imp": int(x.get("impressions", 0)), "cliques": int(x.get("inline_link_clicks", 0) or 0),
                    "lpv": int(ac.get("landing_page_view", 0)), "vc": int(ac.get("view_content", 0)), "ic": int(ac.get("initiate_checkout", 0)),
                    "compras": int(ac.get("purchase", 0)), "valor": round(av.get("purchase", 0), 2), "leads": int(ac.get("lead", 0)),
                    "assin": int(cv.get("subscribe_total", 0)), "v_assin": round(cvv.get("subscribe_total", 0), 2)})
            nxt = r.get("paging", {}).get("next")
            if not nxt: break
            r = json.load(urllib.request.urlopen(nxt, timeout=90))
    return linhas, alertas

def quiz():
    k = env("QUIZ_KEY_JESSICA"); dias = {}
    d = dt.date(2026, 11, 27)
    while d <= HOJE:
        r = json.load(urllib.request.urlopen(f"https://jessica-quiz-ssd.netlify.app/api/resumo?k={k}&de={d}&ate={d}", timeout=90))
        t = defaultdict(int)
        for an, v in r.get("porAnuncio", {}).items():
            if " | " not in an or re.search(r"teste|audit", an, re.I): continue  # só anúncio real (sem robô de revisão e sem teste)
            for c in ("visitas", "inicio", "resultado", "vsl", "oferta", "checkout"): t[c] += v.get(c, 0)
        dias[d.isoformat()] = {"anuncio": dict(t), "versoes": r.get("comparaVersoes", {})}
        d += dt.timedelta(days=1)
    return dias

def greenn():
    # Junta TODOS os arquivos greenn_dias_*.txt (14/12/2026): para cada dia vale o arquivo de leitura mais recente
    # que cobre aquele dia. Assim um arquivo só de dezembro (outra rotina) não apaga novembro.
    arqs = glob.glob(os.path.join(RAIZ, "vendas-greenn", "greenn_dias_*.txt"))
    if not arqs: return [], None
    per = lambda f: re.search(r"_(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})\.txt$", f).groups()
    lidos = []
    for arq in arqs:
        de, ate = per(arq)
        ate = (dt.date.fromisoformat(ate) - dt.timedelta(days=1)).isoformat()  # o dia da leitura fica parcial
        linhas = []
        for l in open(arq, encoding="utf-8"):
            if l.startswith("# lido_ate:"): ate = l.split(":", 1)[1].strip()  # CSV exportado: vale até a data informada
            if l.startswith("#") or not l.strip(): continue
            c = l.strip().split(";")
            dia, oferta = c[0], c[1]
            n = [float(x) for x in c[3:14]]
            linhas.append({"d": dia, "oferta": oferta, "f": "black" if "BLACK" in oferta.upper() else ("desafio" if "DESAFIO" in oferta.upper() else "perpetuo"),  # decisão da Delaine (09/12, opção A): toda a oferta Black (até 19/11) fica na Black
                "pagas": int(n[0]), "bruto": n[1], "cobrado": n[2], "liquido_dn": n[3], "aguardando": int(n[4]), "v_aguardando": n[5],
                "estornos": int(n[6]), "v_estorno": n[7], "pix": int(n[8]), "cartao": int(n[9])})
        lidos.append((per(arq)[1], de, ate, linhas))
    lidos.sort(key=lambda x: x[0])   # do arquivo mais antigo para o mais novo
    dono = {}                         # dia -> arquivo mais novo que cobre o dia
    for k, (_, de, ate, _l) in enumerate(lidos):
        d = dt.date.fromisoformat(de)
        while d <= dt.date.fromisoformat(ate):
            dono[d.isoformat()] = k; d += dt.timedelta(days=1)
    linhas = [x for k, (_, de, ate, ls) in enumerate(lidos) for x in ls if dono.get(x["d"]) == k]
    ate = max(x[2] for x in lidos)
    return linhas, ate

def greenn_vendas():
    # vendas pagas uma a uma com a origem pela UTM (gravado pelo csv_para_dias.py desde 01/12/2026)
    arqs = sorted(glob.glob(os.path.join(RAIZ, "vendas-greenn", "greenn_vendas_*.json")))
    return json.load(open(arqs[-1], encoding="utf-8")) if arqs else []

def vendas_utm(antes, rast):
    """Vendas pagas uma a uma com a origem (UTM), sem dado pessoal (17/12/2026). Até a data do arquivo vendas_utm_*.txt
    (leitura da Greenn no Chrome); depois, as vendas do webhook (aba Rastreamento). Na nuvem, o arquivo vem do dados.json anterior."""
    arqs = sorted(glob.glob(os.path.join(RAIZ, "vendas-greenn", "vendas_utm_*.txt")))
    if arqs and not NUVEM:
        base, ate = [], re.search(r"_a_(\d{4}-\d{2}-\d{2})", arqs[-1]).group(1)
        for l in open(arqs[-1], encoding="utf-8"):
            if l.startswith("#") or not l.strip(): continue
            c = l.rstrip("\n").split(";")
            base.append({"d": c[0][:10], "h": c[0][11:16], "oferta": c[1], "valor": float(c[2] or 0), "src": c[3], "camp": c[5], "ad": c[6], "termo": c[7],
                         "pg": c[8], "dn1_src": c[9], "dn1_camp": c[10], "fonte": "greenn"})
    else:
        base = [v for v in (antes or []) if v.get("fonte") == "greenn"]
        ate = max((v["d"] for v in base), default="2026-10-31")
    for d, x in ((rast or {}).get("dias") or {}).items():
        if d <= ate: continue
        for v in x.get("vendas", []):
            if v.get("status") not in ("paid", "approved"): continue
            u, f = v.get("ultima") or {}, v.get("primeira") or {}
            base.append({"d": d, "h": str(v.get("quando") or "")[11:16], "oferta": v.get("oferta") or v.get("produto") or "", "valor": float(v.get("valor") or 0),
                         "src": u.get("src", ""), "camp": u.get("camp", ""), "ad": u.get("ad", ""), "termo": u.get("termo", ""), "pg": v.get("pagina_compra") or "",
                         "dn1_src": f.get("src", ""), "dn1_camp": f.get("camp", ""), "fonte": "webhook"})
    return sorted(base, key=lambda v: (v["d"], v["h"]))

def organico():
    # lê o que a rotina do orgânico já gravou (Business Suite + comentários no instagram.com); não abre navegador
    base = os.path.join(os.path.dirname(RAIZ), "organico", "dados")
    out = {"posts": [], "grupos": {}, "serie": {}, "lido": None}
    try:
        c = json.load(open(os.path.join(base, "compra.json"), encoding="utf-8"))
        out["grupos"] = c.get("grupos", {})
        for x in c["posts"]:
            m = re.search(r"comenta\s+([A-ZÀ-Úa-zà-ú]+(?:\s+QUERO)?)", x.get("cta") or "", re.I)
            palavra = (m.group(1) if m else (x.get("cta") or "")).strip().upper()
            palavra = next((w for w in ("EU QUERO", "SSD", "BLACK", "DESAFIO") if w in palavra or w in (x.get("cta") or "").upper()), palavra.strip("() "))
            out["posts"].append({k: x.get(k) for k in ("code", "data", "leg", "grupo", "anuncio", "lidos", "compra", "pct", "coment_total", "pedidos_est", "alcance", "views", "seguidores", "salv")} | {"palavra": palavra})
        out["lido"] = dt.date.fromtimestamp(os.path.getmtime(os.path.join(base, "compra.json"))).isoformat()
    except Exception as e: out["erro"] = str(e)
    # posts lidos direto no Business Suite (sem contagem de pedidos): entram os que ainda não estão na leitura de comentários
    bsp = sorted(glob.glob(os.path.join(base, "bs", "bs_posts_*.json")))
    if bsp:
        b = json.load(open(bsp[-1], encoding="utf-8")); ja = {(x["data"], (x["leg"] or "")[:25]) for x in out["posts"]}
        for x in b["posts"]:
            cta = (x.get("cta") or "").upper()
            palavra = next((w for w in ("EU QUERO", "SSD", "BLACK", "DESAFIO") if w in cta), "")
            reg = {"code": None, "data": x["data"], "leg": x["leg"], "grupo": "bs", "anuncio": False, "lidos": None, "compra": None, "pct": None,
                   "coment_total": x["coment"], "pedidos_est": None, "alcance": x["alcance"], "views": x["views"], "seguidores": x["seguidores"],
                   "salv": x["salv"], "palavra": palavra, "tipo": x["tipo"], "compart": x["compart"]}
            if (x["data"], x["leg"][:25]) in ja:
                for o in out["posts"]:
                    if o["data"] == x["data"] and (o["leg"] or "")[:25] == x["leg"][:25]: o.update({k: reg[k] for k in ("alcance", "views", "seguidores", "salv", "coment_total")})
            else: out["posts"].append(reg)
        out["lido_bs"] = re.search(r"_a_(\d{4}-\d{2}-\d{2})", bsp[-1]).group(1)
    series = sorted(glob.glob(os.path.join(base, "bs", "serie_mensal_*.json")))
    if series:
        sj = json.load(open(series[-1], encoding="utf-8"))
        out["serie"] = {k: sj.get(k) for k in ("dias", "alcance_organico", "visualizacoes_ig_organico")}
    return out

def _get(url, timeout=120):
    return json.load(urllib.request.urlopen(url, timeout=timeout))

def _utc_para_brt(s):
    s = str(s or "").strip()
    if not s: return ""
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T"))
        if d.tzinfo is None: d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone(dt.timedelta(hours=-3))).date().isoformat()
    except ValueError: return s[:10]

def classe(oferta):
    o = oferta.upper()
    return "black" if "BLACK" in o else ("desafio" if "DESAFIO" in o else "perpetuo")

def greenn_webhook(manual_ate):
    """Vendas dos dias depois da última leitura da Greenn, somadas por dia e oferta a partir do webhook novo.
    Devolve (linhas, ok). Sem chave ou com erro: ([], False) e o relatório fica só com a leitura."""
    k = env("GREENN_KEY_JESSICA")
    if not k: return [], False
    ini = WEBHOOK_DESDE
    if manual_ate: ini = max(ini, (dt.date.fromisoformat(manual_ate) + dt.timedelta(days=1)).isoformat())
    if ini > HOJE.isoformat(): return [], True
    try: evs = _get(f"{RECEPTOR}/greenn-dn?k={k}&desde={ini}")["eventos"]
    except Exception as e:
        print("webhook não lido:", str(e)[:150]); return [], False
    venda = {}
    for e in sorted(evs, key=lambda e: e.get("recebido", "")):
        c = e.get("corpo") or {}; s = c.get("sale") or {}
        sid = str(s.get("id") or "")
        if sid.isdigit() and int(sid) >= 1000000: venda[sid] = e      # fica o último status de cada venda
    ag = {}
    for e in venda.values():
        c = e["corpo"]; s = c.get("sale") or {}
        st = str(c.get("currentStatus") or s.get("status") or "").lower()
        oferta = str((c.get("offer") or {}).get("name") or c.get("oferta") or (c.get("product") or {}).get("name") or "").strip()
        dia = _utc_para_brt(s.get("paid_at") if st == "paid" and s.get("paid_at") else (s.get("created_at") or e.get("recebido")))
        if dia < ini: continue
        valor = float(s.get("amount") or 0); total = float(s.get("total") or valor)
        a = ag.setdefault((dia, oferta), {"d": dia, "oferta": oferta, "f": classe(oferta), "pagas": 0, "bruto": 0.0, "cobrado": 0.0, "liquido_dn": 0.0,
                                         "aguardando": 0, "v_aguardando": 0.0, "estornos": 0, "v_estorno": 0.0, "pix": 0, "cartao": 0, "fonte": "webhook"})
        if st in ("paid", "approved"):
            a["pagas"] += 1; a["bruto"] += valor; a["cobrado"] += total; a["liquido_dn"] += round(valor * 0.379, 2)
            a["pix" if str(s.get("method") or "").upper() == "PIX" else "cartao"] += 1
        elif st in ("waiting_payment", "pending"): a["aguardando"] += 1; a["v_aguardando"] += valor
        elif "refund" in st or "charge" in st: a["estornos"] += 1; a["v_estorno"] += valor
    return sorted(ag.values(), key=lambda x: (x["d"], x["oferta"])), True

def _brt_hora(v):
    """'2026-12-16T04:30:21.000000Z' -> '2026-12-16 01:30' (horário de Brasília); vazio se não tiver."""
    if not v: return ""
    try: return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=-3))).strftime("%Y-%m-%d %H:%M")
    except ValueError: return ""

def pedidos(antes):
    """Pedidos da Greenn um a um, sem dado pessoal (18/12/2026), para separar os Pix gerados em duplicidade.
    Base: o que já estava no dados.json + os arquivos pedidos_greenn_*.json do computador (CSV da Greenn, csv_para_pedidos.py).
    Por cima, os avisos do webhook (último status de cada venda). A pessoa é um código: hash do CPF com a chave GREENN_KEY_JESSICA."""
    import hashlib
    ped = {p["id"]: p for p in (antes or []) if p.get("id")}
    if not NUVEM:
        for arq in sorted(glob.glob(os.path.join(RAIZ, "vendas-greenn", "pedidos_greenn_*.json"))):
            for p in json.load(open(arq, encoding="utf-8")): ped[p["id"]] = p
    k = env("GREENN_KEY_JESSICA")
    if not k: return sorted(ped.values(), key=lambda x: (x["d"], x["h"]))
    try: evs = _get(f"{RECEPTOR}/greenn-dn?k={k}&desde={WEBHOOK_DESDE}")["eventos"]
    except Exception as e:
        print("pedidos: webhook não lido:", str(e)[:150]); return sorted(ped.values(), key=lambda x: (x["d"], x["h"]))
    for e in sorted(evs, key=lambda e: e.get("recebido", "")):
        c = e.get("corpo") or {}; s = c.get("sale") or {}; cl = c.get("client") or {}
        sid = str(s.get("id") or "")
        if not (sid.isdigit() and int(sid) >= 1000000): continue
        st = str(c.get("currentStatus") or s.get("status") or "").lower()
        if not st: continue
        base = re.sub(r"\D", "", str(cl.get("document") or cl.get("cpf_cnpj") or "")) or str(cl.get("email") or "").strip().lower()
        oferta = str((c.get("offer") or {}).get("name") or c.get("oferta") or "").upper()
        plano = next((x.capitalize() for x in ("DESAFIO", "ANUAL", "SEMESTRAL", "MENSAL") if x in oferta), oferta.title())
        criado = s.get("created_at") or e.get("recebido") or ""
        try: h = dt.datetime.fromisoformat(criado.replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=-3))).strftime("%H:%M")
        except ValueError: h = ""
        met = str(s.get("method") or "").upper()
        ant = ped.get(sid, {})
        ped[sid] = {"id": sid, "d": ant.get("d") or _utc_para_brt(criado), "h": ant.get("h") or h, "valor": float(s.get("amount") or ant.get("valor") or 0),
                    "plano": ant.get("plano") or plano, "metodo": "pix" if met == "PIX" else "cartao" if "CARD" in met else met.lower(), "status": st,
                    "p": hashlib.sha256((k + "|" + base).encode()).hexdigest()[:10] if base else ant.get("p", ""),
                    "contrato": bool(s.get("contract_id") or c.get("client_has_contract_id") or ant.get("contrato")), "fonte": "webhook",
                    "pg": _brt_hora(s.get("paid_at")) or ant.get("pg", "")}
    return sorted(ped.values(), key=lambda x: (x["d"], x["h"]))

def rastreamento(antes):
    """Jornada das vendas (visitas, cliques no checkout, vendas do webhook e o que o pixel marcou), dia a dia.
    Reaproveita os dias fechados que já estavam no dados.json; busca de novo só ontem e hoje. Sem nome de cliente."""
    k = env("RELATORIO_KEY_JESSICA")
    dias = {d: v for d, v in ((antes or {}).get("dias") or {}).items() if d >= RASTREIO_DESDE}
    if not k: return {"desde": RASTREIO_DESDE, "dias": dias, "erro": "sem chave"} if dias else None
    d = dt.date.fromisoformat(RASTREIO_DESDE); erro = None
    while d <= HOJE:
        ds = d.isoformat()
        if ds in dias and d < HOJE - dt.timedelta(days=1): d += dt.timedelta(days=1); continue
        try: r = _get(f"{RECEPTOR}/relatorio?k={k}&de={ds}&ate={ds}", timeout=60)
        except Exception as e: erro = f"{ds}: {str(e)[:120]}"; d += dt.timedelta(days=1); continue
        vendas = []
        for v in r.get("vendas", []):
            vendas.append({"quando": v.get("quando"), "status": v.get("status"), "valor": v.get("valor"), "produto": v.get("produto"), "oferta": v.get("oferta"),
                           "ultima": v.get("ultima"), "primeira": v.get("primeira"), "pagina_compra": v.get("pagina_da_compra"), "ligado_por": v.get("ligado_por"),
                           "caminho": [{"q": x.get("quando"), "e": x.get("evento"), "p": x.get("pagina")} for x in (v.get("caminho") or [])][:12],
                           "capi": v.get("meta_comprareal")})
        mt = r.get("meta") or {}
        dias[ds] = {"resumo": {k2: r["resumo"].get(k2, 0) for k2 in ("visitas", "pessoas", "checkouts", "leads")},
                    "pag": dict(r.get("por_pagina") or []), "orig": dict(r.get("por_origem") or []), "chk": dict(r.get("checkouts_por_pagina") or []),
                    "pixel": sum(x.get("compras", 0) for x in mt.get("linhas", [])), "pixel_ok": "erro" not in mt, "vendas": vendas}
        d += dt.timedelta(days=1)
    out = {"desde": RASTREIO_DESDE, "dias": dias}
    if erro: out["erro"] = erro
    return out

if __name__ == "__main__":
    caminho = os.path.join(SITE, "dados.json")
    antes = json.load(open(caminho, encoding="utf-8")) if os.path.exists(caminho) else {}
    m, alertas = meta()
    if not m:   # Meta fora do ar ou token vencido: não publica relatório zerado
        if not antes.get("meta"): raise SystemExit("Meta não lido e sem dados anteriores: nada gravado")
        m = antes["meta"]; alertas.append("Meta não lido nesta atualização: investimento da última leitura")
    if NUVEM:   # na nuvem não há navegador nem arquivos locais: a leitura da Greenn e o orgânico vêm do dados.json anterior
        g = [x for x in antes.get("greenn", []) if x.get("fonte") != "webhook"]
        g_man = antes.get("greenn_manual_ate") or antes.get("greenn_ate")
        gv, org = antes.get("greenn_vendas", []), antes.get("organico", {})
    else:
        g, g_man = greenn(); gv, org = greenn_vendas(), organico()
    gw, w_ok = greenn_webhook(g_man)
    if w_ok:
        g = [x for x in g if not g_man or x["d"] <= g_man] + gw
        g_ate = max(HOJE.isoformat(), g_man or "")
    else:
        g_ate = g_man; alertas.append("Webhook da Greenn não lido: vendas só até a última leitura")
    try: q = quiz()
    except Exception as e: q = antes.get("quiz", {}); alertas.append(f"Quiz não lido ({str(e)[:80]})")
    rs = rastreamento(antes.get("rastreamento"))
    vu = vendas_utm(antes.get("vendas_utm"), rs)
    pd = pedidos(antes.get("pedidos"))
    dados = {"gerado": (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).strftime("%d/%m/%Y %H:%M"), "hoje": HOJE.isoformat(), "config": CONFIG,
             "meta": m, "greenn": g, "greenn_ate": g_ate, "greenn_manual_ate": g_man, "greenn_webhook": w_ok,
             "greenn_vendas": gv, "quiz": q, "organico": org, "rastreamento": rs, "vendas_utm": vu, "pedidos": pd, "alertas": alertas, "nuvem": NUVEM}
    os.makedirs(SITE, exist_ok=True)
    json.dump(dados, open(caminho, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("ok", len(m), "linhas Meta ·", len(g), "linhas Greenn até", g_ate, f"(leitura até {g_man}, webhook {len(gw)} linhas)",
          "· rastreio", len((rs or {}).get("dias", {})), "dias ·", len(alertas), "alertas")
    for a in alertas: print("  !", a)
