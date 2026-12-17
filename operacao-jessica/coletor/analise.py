# Análise da operação Jéssica (17/12/2026): funis por página, criativos (etapas e fadiga) e histórico da conta.
# Lê site/dados.json e site/anuncios.json (os dois já gerados) e grava site/analise.json, que as abas Funis, Criativos
# (etapas) e Histórico do relatório leem. Roda no computador e na nuvem, depois do coletar.py e do anuncios.py.
# Regras: skill relatorio-de-performance (testado = 1 teto gasto; fadiga em janela de 7 e 14 dias; idade pelo created_time).
import json, os, re, unicodedata, datetime as dt
from collections import defaultdict
from coletar import SITE, HOJE

IMP = 1.1383
norm = lambda t: re.sub(r"\s+", " ", unicodedata.normalize("NFD", re.sub(r"^\[[AB]\]\s*", "", str(t or ""))).encode("ascii", "ignore").decode().lower()).strip()[:28]
D = json.load(open(os.path.join(SITE, "dados.json"), encoding="utf-8"))
A = json.load(open(os.path.join(SITE, "anuncios.json"), encoding="utf-8"))
hoje = HOJE.isoformat()
mes_ini = hoje[:8] + "01"
add = lambda s, n: (dt.date.fromisoformat(s) + dt.timedelta(days=n)).isoformat()
TETO = {"pagina": 150, "quiz": 150, "black": 150, "desafio": 10, "perpetuo": 150}

# ---------- funis: cada página de destino é um funil ----------
NOMES = [  # (regra no destino, chave, nome, tipo)
    (r"^anual\.[^/]*/v3", "anual-v3", "Página anual · versão 3", "pagina"),
    (r"^anual\.[^/]*/v2", "anual-v2", "Página anual · versão 2", "pagina"),
    (r"^anual\.", "anual", "Página anual (principal)", "pagina"),
    (r"^treino\.[^/]*/planos", "treino-planos", "Página treino · planos", "pagina"),
    (r"^treino\.", "treino", "Página treino (nova, da DN)", "pagina"),
    (r"^quiz\.[^/]*/etapas", "quiz-etapas", "Quiz em etapas", "quiz"),
    (r"^quiz\.", "quiz-conversa", "Quiz em conversa", "quiz"),
    (r"^desafio7\.", "desafio", "Desafio 7 Dias (R$ 19,90)", "desafio"),
    (r"^black\.", "black-vendas", "Black · página de vendas", "black"),
    (r"^vip\.", "black-lead", "Black · captação do grupo VIP", "black"),
    (r"instagram\.com", "seguidores", "Distribuição · seguidores", "distribuicao"),
]
def funil_de(dest, f):
    for rx, k, n, t in NOMES:
        if dest and re.search(rx, dest): return k
    return "seguidores" if f == "distribuicao" else ("outros-" + (f or "x"))
INFO = {k: {"nome": n, "tipo": t} for _, k, n, t in NOMES}

ads = {a["id"]: a for a in A["ads"]}
for a in ads.values(): a["funil"] = funil_de(a.get("dest", ""), a.get("f"))

def vazio(): return {"gasto": 0.0, "imp": 0, "cliques": 0, "lpv": 0, "ic": 0, "compras": 0, "v3": 0}
JANELAS = {"mes": (mes_ini, hoje), "7d": (add(hoje, -6), hoje), "3d": (add(hoje, -2), hoje), "nov": ("2026-10-15", "2026-11-30")}
fun = defaultdict(lambda: {"j": {j: vazio() for j in JANELAS}, "dias": defaultdict(float), "ads": set(), "primeiro": None, "ultimo": None, "utms": set()})
for l in A["linhas"]:
    a = ads.get(l["ad"]);
    if not a: continue
    F = fun[a["funil"]]
    F["dias"][l["d"]] += l["gasto"] * IMP; F["ads"].add(a.get("img") or a["nome"])
    if a.get("utm"): F["utms"].add(a["utm"])
    F["primeiro"] = min(F["primeiro"] or l["d"], l["d"]); F["ultimo"] = max(F["ultimo"] or l["d"], l["d"])
    for j, (i, f) in JANELAS.items():
        if i <= l["d"] <= f:
            t = F["j"][j]
            t["gasto"] += l["gasto"] * IMP
            for k in ("imp", "cliques", "lpv", "ic", "compras", "v3"): t[k] += l.get(k, 0)

# vendas reais por funil: UTM da venda (leitura da Greenn + webhook) -> funil pela utm_campaign dos anúncios ou pela página da compra
utm_funis = defaultdict(set)
for a in ads.values():
    if a.get("utm"): utm_funis[a["utm"]].add(a["funil"])
def funil_da_venda(v):
    pg = (v.get("pg") or "").replace("https://", "")
    if pg:
        k = funil_de(pg, None)
        if not k.startswith("outros"): return k
    c = v.get("camp") or ""
    fs = utm_funis.get(c)
    if fs and len(fs) == 1: return next(iter(fs))
    if fs: return sorted(fs, key=lambda k: -fun[k]["j"]["mes"]["gasto"])[0]
    src = (v.get("src") or "").lower()
    if src in ("ig", "instagram") or "link_in_bio" in (v.get("ad") or ""): return "bio"
    if src in ("meta", "facebook", "fb"): return "anuncio-sem-campanha"
    if "DESAFIO" in (v.get("oferta") or "").upper(): return "desafio-sem-utm"
    return "sem-utm"
vendas = D.get("vendas_utm") or []
real = defaultdict(lambda: {j: {"n": 0, "v": 0.0} for j in JANELAS})
for v in vendas:
    k = funil_da_venda(v); v["funil"] = k
    for j, (i, f) in JANELAS.items():
        if i <= v["d"] <= f: real[k][j]["n"] += 1; real[k][j]["v"] += v["valor"]

# visitas e cliques medidos nas páginas (desde 14/12)
rast = defaultdict(lambda: {"visitas": 0, "checkouts": 0})
for d, x in ((D.get("rastreamento") or {}).get("dias") or {}).items():
    if not (add(hoje, -6) <= d <= hoje): continue
    for p, n in (x.get("pag") or {}).items(): rast[funil_de(p, None)]["visitas"] += n
    for p, n in (x.get("chk") or {}).items(): rast[funil_de(p, None)]["checkouts"] += n

funis = []
for k, F in fun.items():
    ativo = F["j"]["mes"]["gasto"] > 0
    funis.append({"k": k, **INFO.get(k, {"nome": k, "tipo": "outros"}), "ativo": ativo, "primeiro": F["primeiro"], "ultimo": F["ultimo"],
                  "rodando": F["ultimo"] >= add(hoje, -1), "criativos": len(F["ads"]), "utms": sorted(F["utms"]),
                  "j": F["j"], "real": real.get(k), "rast7": rast.get(k), "dias": {d: round(v, 2) for d, v in sorted(F["dias"].items()) if d >= "2026-11-01"}})
funis.sort(key=lambda x: (not x["ativo"], -x["j"]["mes"]["gasto"], -x["j"]["nov"]["gasto"]))
sem_funil = {k: v for k, v in real.items() if k not in fun}

# ---------- criativos: um conceito = mesmo nome de criativo (o mesmo vídeo em várias campanhas é repetição) ----------
conc = {}
for a in ads.values():
    c = conc.setdefault(a.get("img") or a["nome"], {"nome": a.get("img") or a["nome"], "criado": a.get("criado") or "9999", "ads": [], "funis": set(), "ativo": False, "video": False, "f": a.get("f")})
    c["ads"].append(a["id"]); c["funis"].add(a["funil"]); c["video"] |= bool(a.get("video"))
    if a.get("criado") and a["criado"] < c["criado"]: c["criado"] = a["criado"]
    if a.get("status") == "ACTIVE": c["ativo"] = True
por_ad = defaultdict(list)
for l in A["linhas"]: por_ad[l["ad"]].append(l)
# régua no pixel: o pixel marca menos que a Greenn; a régua de R$ 150 vira 150 ÷ (pixel/real) do mês na página
pix_pag = sum(F["j"]["mes"]["compras"] for k, F in fun.items() if INFO.get(k, {}).get("tipo") == "pagina")
real_pag = next((x for x in [None]), None)
g_mes = [x for x in D["greenn"] if mes_ini <= x["d"] <= hoje]
real_perp = sum(x["pagas"] for x in g_mes if x["f"] == "perpetuo")
fator = (pix_pag / real_perp) if real_perp and pix_pag else 1.0
fator = min(max(fator, 0.3), 1.0)
reg = lambda f: TETO.get(f, 150) / fator

def soma(ls, i, f):
    t = vazio()
    for l in ls:
        if i <= l["d"] <= f:
            t["gasto"] += l["gasto"] * IMP
            for k in ("imp", "cliques", "lpv", "ic", "compras", "v3"): t[k] += l.get(k, 0)
    return t
criativos = []
for c in conc.values():
    ls = [l for i in c["ads"] for l in por_ad[i]]
    if not ls: continue
    dias = sorted({l["d"] for l in ls}); ini1 = dias[0]; fim1 = dias[-1]
    tipo = "desafio" if "desafio" in c["funis"] else ("quiz" if any(k.startswith("quiz") for k in c["funis"]) else ("black" if c["f"] == "black" else ("distribuicao" if c["funis"] <= {"seguidores"} else "pagina")))
    r = reg(tipo); teto = TETO.get(tipo, 150)
    w = {"3": soma(ls, add(hoje, -2), hoje), "7": soma(ls, add(hoje, -6), hoje), "14": soma(ls, add(hoje, -13), hoje), "30": soma(ls, add(hoje, -29), hoje), "max": soma(ls, "2000", hoje)}
    # melhor janela de 7 dias (auge) e primeiro dia de fadiga
    melhor, dia_fad, d = None, None, dt.date.fromisoformat(ini1)
    while d.isoformat() <= fim1:
        s7 = soma(ls, (d - dt.timedelta(days=6)).isoformat(), d.isoformat())
        if s7["gasto"] >= r * 0.5:
            cpa = s7["gasto"] / s7["compras"] if s7["compras"] else None
            if cpa and (melhor is None or cpa < melhor[1]): melhor = (d.isoformat(), cpa)
            if melhor and melhor[1] <= r and (cpa is None or cpa > 1.3 * r) and dia_fad is None: dia_fad = d.isoformat()
            if cpa and cpa <= 1.3 * r: dia_fad = None
        d += dt.timedelta(days=1)
    foi_bom = bool(melhor and melhor[1] <= r)
    cpa7 = w["7"]["gasto"] / w["7"]["compras"] if w["7"]["compras"] else None
    cpa14 = w["14"]["gasto"] / w["14"]["compras"] if w["14"]["compras"] else None
    rodando = fim1 >= add(hoje, -1)
    testado = w["max"]["gasto"] >= (3 * teto if tipo == "desafio" else teto)
    if tipo == "distribuicao": etapa = "distribuicao"
    elif not testado: etapa = ("nao-testado-sem-verba" if c["ativo"] else "nao-testado-parado")
    elif not rodando: etapa = "aprendizado" if foi_bom else "testado-nao-vendeu" if not w["max"]["compras"] else "pausado"
    elif foi_bom and (cpa7 is None or cpa7 > 1.3 * r) and (cpa14 is None or cpa14 > 1.3 * r) and w["7"]["gasto"] >= r: etapa = "fadigou"
    elif foi_bom and (cpa7 is None or cpa7 > 1.3 * r) and w["7"]["gasto"] >= r * 0.5: etapa = "esfriando"
    elif cpa7 and cpa7 <= r: etapa = "escala" if (dt.date.fromisoformat(hoje) - dt.date.fromisoformat(c["criado"] if c["criado"] != "9999" else ini1)).days >= 8 else "vendendo"
    elif cpa7 and cpa7 <= 1.3 * r: etapa = "vendendo"
    elif not foi_bom and w["max"]["gasto"] >= 2 * r and not (cpa7 and cpa7 <= 1.3 * r): etapa = "nunca-foi-bom"
    else: etapa = "observar"
    # sinais de cansaço: CTR e gancho dos 7 primeiros dias × últimos 7 dias com gasto
    pri = soma(ls, ini1, add(ini1, 6)); ult = soma(ls, add(fim1, -6), fim1)
    tx = lambda t, a, b: (t[a] / t[b]) if t[b] else None
    criativos.append({"nome": c["nome"], "criado": c["criado"] if c["criado"] != "9999" else ini1, "primeiro_gasto": ini1, "ultimo_gasto": fim1,
        "tipo": tipo, "funis": sorted(c["funis"]), "video": c["video"], "ativo": c["ativo"], "rodando": rodando, "testado": testado, "etapa": etapa,
        "regua_pixel": round(r, 2), "auge": melhor and {"dia": melhor[0], "cpa": round(melhor[1], 2)}, "fadiga": dia_fad,
        "dias_bom": (dt.date.fromisoformat(dia_fad) - dt.date.fromisoformat(ini1)).days if dia_fad and foi_bom else None,
        "j": {k: {"gasto": round(v["gasto"], 2), "compras": v["compras"], "ic": v["ic"], "imp": v["imp"], "cliques": v["cliques"], "v3": v["v3"]} for k, v in w.items()},
        "ctr_ini": tx(pri, "cliques", "imp"), "ctr_fim": tx(ult, "cliques", "imp"), "gancho_ini": tx(pri, "v3", "imp") if c["video"] else None, "gancho_fim": tx(ult, "v3", "imp") if c["video"] else None,
        "real": sum(1 for v in vendas if v.get("ad") and norm(v["ad"]) == norm(c["nome"])),
        "real_valor": round(sum(v["valor"] for v in vendas if v.get("ad") and norm(v["ad"]) == norm(c["nome"])), 2)})
criativos.sort(key=lambda x: -x["j"]["30"]["gasto"])
novos = [c for c in criativos if c["criado"] >= mes_ini and c["tipo"] != "distribuicao"]
resumo_cr = {"total": len([c for c in criativos if c["tipo"] != "distribuicao"]), "testados": sum(1 for c in criativos if c["testado"] and c["tipo"] != "distribuicao"),
             "novos_mes": len(novos), "novos_testados": sum(1 for c in novos if c["testado"]), "rodando": sum(1 for c in criativos if c["rodando"]),
             "ultimo_novo": max((c["criado"] for c in criativos), default=None), "fator_pixel": round(fator, 2),
             "etapas": {e: sum(1 for c in criativos if c["etapa"] == e) for e in sorted({c["etapa"] for c in criativos})}}
vida = sorted(c["dias_bom"] for c in criativos if c["dias_bom"] is not None)
resumo_cr["vida_mediana"] = vida[len(vida) // 2] if vida else None

# ---------- histórico da conta ----------
SEM = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
gasto_dia = defaultdict(float)
for x in D["meta"]:
    if x["f"] not in ("black", "distribuicao"): gasto_dia[x["d"]] += x["gasto"] * IMP
vend_dia = defaultdict(lambda: [0, 0.0])
for x in D["greenn"]:
    if x["f"] == "black": continue
    vend_dia[x["d"]][0] += x["pagas"]; vend_dia[x["d"]][1] += x["bruto"]
sem = {s: {"dias": 0, "vendas": 0, "bruto": 0.0, "gasto": 0.0} for s in SEM}
ate = D.get("greenn_ate") or hoje
d = dt.date(2026, 11, 20)   # fim da Black (19/11): daqui em diante só o perpétuo
while d.isoformat() <= ate:
    s = sem[SEM[d.weekday()]]; ds = d.isoformat()
    s["dias"] += 1; s["vendas"] += vend_dia[ds][0]; s["bruto"] += vend_dia[ds][1]; s["gasto"] += gasto_dia[ds]
    d += dt.timedelta(days=1)
horas = defaultdict(int)
for v in vendas:
    if v.get("h") and "BLACK" not in (v.get("oferta") or "").upper(): horas[int(v["h"][:2])] += 1
# padrão de início das campanhas (pixel, comparação entre fases da mesma campanha)
camp_dias = defaultdict(lambda: defaultdict(lambda: [0.0, 0, 0]))
for x in D["meta"]:
    if x["f"] in ("pagina", "quiz", "desafio"):
        t = camp_dias[(x["c"], x["f"])][x["d"]]; t[0] += x["gasto"] * IMP; t[1] += x["compras"]; t[2] += x["ic"]
FASES = [(1, 3, "1º a 3º dia"), (4, 7, "4º a 7º"), (8, 14, "8º a 14º"), (15, 999, "15º em diante")]
campanhas = []
for (nome, f), dd in camp_dias.items():
    ds = sorted(d for d in dd if dd[d][0] > 0)
    if not ds: continue
    tot = sum(v[0] for v in dd.values())
    if tot < 200: continue
    ini = dt.date.fromisoformat(ds[0]); fases = []
    for a, b, rot in FASES:
        g = c_ = ic = 0
        for d, v in dd.items():
            n = (dt.date.fromisoformat(d) - ini).days + 1
            if a <= n <= b: g += v[0]; c_ += v[1]; ic += v[2]
        fases.append({"fase": rot, "gasto": round(g, 2), "compras": c_, "ic": ic, "cpa": round(g / c_, 2) if c_ else None, "cpc": round(g / ic, 2) if ic else None})
    vivas = [x for x in fases if x["gasto"] >= 50]
    r = reg(f)
    p1 = fases[0]["cpa"]; depois = [x["cpa"] for x in fases[1:] if x["gasto"] >= 50]
    if not depois: padrao = "curta demais"
    else:
        bom1 = p1 is not None and p1 <= 1.3 * r; bomd = min([x for x in depois if x] or [9e9]) <= 1.3 * r
        padrao = ("começou bem e seguiu bem" if bom1 and bomd else "começou bem e piorou" if bom1 else
                  "começou ruim e melhorou" if bomd else "começou ruim e seguiu ruim")
    campanhas.append({"nome": nome, "f": f, "inicio": ds[0], "fim": ds[-1], "dias": len(ds), "gasto": round(tot, 2), "compras": sum(v[1] for v in dd.values()),
                      "fases": fases, "padrao": padrao})
campanhas.sort(key=lambda x: x["inicio"])
pad = defaultdict(int)
for c in campanhas: pad[c["padrao"]] += 1

# ---------- seguidores: a campanha de distribuição não tem link (vai para o perfil), então não leva UTM ----------
seg_gasto = defaultdict(float)
for x in D["meta"]:
    if x["f"] == "distribuicao": seg_gasto[x["d"][:7]] += x["gasto"] * IMP
bio = defaultdict(lambda: [0, 0.0])
for v in vendas:
    if v.get("funil") == "bio": bio[v["d"][:7]][0] += 1; bio[v["d"][:7]][1] += v["valor"]
seg = {"gasto_mes": {k: round(v, 2) for k, v in sorted(seg_gasto.items())}, "bio_mes": {k: {"n": v[0], "v": round(v[1], 2)} for k, v in sorted(bio.items())},
       "inicio": min((x["d"] for x in D["meta"] if x["f"] == "distribuicao"), default=None),
       "bio_dias": sorted([v["d"] for v in vendas if v.get("funil") == "bio"])}

out = {"gerado": D.get("gerado"), "hoje": hoje, "janelas": JANELAS, "funis": funis, "vendas_fora": sem_funil,
       "criativos": criativos, "resumo_criativos": resumo_cr,
       "historico": {"semana": sem, "horas": dict(sorted(horas.items())), "campanhas": campanhas, "padroes": dict(pad), "desde": "2026-11-20"},
       "seguidores": seg, "vendas_lidas": len(vendas), "vendas_ate": max((v["d"] for v in vendas), default=None)}
json.dump(out, open(os.path.join(SITE, "analise.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"), default=list)
print("análise:", len(funis), "funis ·", len(criativos), "criativos ·", len(campanhas), "campanhas ·", len(vendas), "vendas com origem · fator pixel", round(fator, 2))
