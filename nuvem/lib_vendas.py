"""Cópia automática (nuvem/exportar.py) do tradutor de eventos do bater_voomp.py da Brain Pro. Não editar aqui."""
import os, datetime as dt, unicodedata
class comum:  # o bater_voomp usa só o norm() da peça comum
    @staticmethod
    def norm(s): return unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().lower()

URL = "https://painel.brainproacademy.com/api/voomp"
APROVADO = {"paid", "approved", "aprovado", "aprovada", "pago", "paga", "completed", "complete", "concluida", "concluído", "concluido", "sale_approved", "purchase_approved"}
ESTORNO = {"refunded", "reembolsado", "reembolsada", "chargeback", "estornado", "estornada", "canceled", "cancelled", "cancelado", "cancelada"}


def chave():
    k = os.environ.get("VOOMP_KEY_BRAINPRO")
    if not k and os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as r:
            k = winreg.QueryValueEx(r, "VOOMP_KEY_BRAINPRO")[0]
    return (k or "").strip()   # o segredo colado no GitHub pode vir com espaço ou quebra de linha (16/12/2026)


def achatar(d, pre=""):
    """{'a': {'b': 1}} -> {'a.b': 1}, para achar o campo sem saber o formato exato da Voomp."""
    out = {}
    for k, v in (d.items() if isinstance(d, dict) else []):
        n = f"{pre}{k}".lower()
        if isinstance(v, dict): out.update(achatar(v, n + "."))
        elif isinstance(v, list) and v and isinstance(v[0], dict): out.update(achatar(v[0], n + "."))
        else: out[n] = v
    return out


def pegar(f, *nomes):
    for n in nomes:
        for k, v in f.items():
            if (k == n or k.endswith("." + n)) and v not in (None, ""): return v
    return None


def numero(v):
    if v is None: return 0.0
    if isinstance(v, (int, float)): return float(v)
    s = str(v).replace("R$", "").strip()
    if "," in s: s = s.replace(".", "").replace(",", ".")
    try: return float(s)
    except ValueError: return 0.0


def etapa(status):
    """Classifica pelo status exato (o "unpaid" da Greenn contém "paid" e não é venda)."""
    s = status.strip().lower().replace("-", "_").replace(" ", "_")
    if any(x in s for x in ("abandon", "checkout_abandoned", "cart")): return "abandonado"
    if any(x in s for x in ("unpaid", "not_paid", "nao_paga", "não_paga", "expired", "expirad")): return "nao_paga"
    if any(x in s for x in ("refus", "recus", "declin", "denied", "fail")): return "recusada"
    if any(x in s for x in ("waiting", "pending", "aguard", "pendente", "processing")): return "aguardando"
    if s in ESTORNO or any(x in s for x in ("refund", "reembols", "chargeback", "chargedback", "estorn")): return "estorno"
    if s in APROVADO: return "paga"
    return "outro"


def produto_por_texto(t):
    s = comum.norm(t or "")
    if "vagal" in s: return "vagal"
    if "tdcs" in s: return "tdcs"
    if "pos-gradua" in s or "pos gradua" in s or "neurociencias" in s: return "pos"
    if "grupo de estudo" in s: return "grupo-estudo"
    return "outros"


def normalizar_asaas(ev):
    """Asaas (26/11/2026): um webhook por conta, com event = PAYMENT_RECEIVED etc. e o pagamento em payment.
    O produto sai da descrição da cobrança. Mesma regra da página /hoje/ (receptor/netlify/functions/hoje.mjs)."""
    corpo = ev.get("corpo") or {}
    p = corpo.get("payment") or {}
    e = str(corpo.get("event") or "").upper()
    if e in ("PAYMENT_RECEIVED", "PAYMENT_CONFIRMED", "PAYMENT_RECEIVED_IN_CASH"): et = "paga"
    elif "REFUND" in e or "CHARGEBACK" in e or e == "PAYMENT_DELETED": et = "estorno"
    elif "REFUSED" in e or "REPROVED" in e: et = "recusada"
    elif e == "PAYMENT_OVERDUE": et = "nao_paga"
    elif e in ("PAYMENT_CREATED", "PAYMENT_AWAITING_RISK_ANALYSIS", "PAYMENT_UPDATED", "PAYMENT_AUTHORIZED"): et = "aguardando"
    else: et = "outro"
    dia = str((p.get("clientPaymentDate") or p.get("paymentDate") or p.get("confirmedDate")) if et == "paga" else p.get("dateCreated") or "")[:10]
    if not dia[:4].isdigit():
        dia = (dt.datetime.fromisoformat(ev["recebido"].replace("Z", "+00:00")) - dt.timedelta(hours=3)).date().isoformat()
    prod = ev.get("produto") if ev.get("produto") not in (None, "", "asaas") else produto_por_texto(p.get("description"))
    return {"id": str(p.get("id") or ev["recebido"]), "dia": dia, "produto": prod, "plataforma": "asaas",
            "produto_voomp": str(p.get("description") or ""), "status": e.lower(), "aprovada": et == "paga", "estorno": et == "estorno",
            "etapa": et, "motivo": "", "valor": round(numero(p.get("value")), 2), "metodo": str(p.get("billingType") or ""),
            "utm_campaign": "", "utm_content": "", "src": "", "utm_source": "", "utm_medium": "", "oferta": "", "parcela": int(numero(p.get("installmentNumber"))) or None,
            "liquido": numero(p.get("netValue")), "recebido": ev["recebido"]}


# Origem da venda (07/12/2026). Links do orgânico seguem o padrão da página da bio (lp.brainproacademy.com/links):
#   utm_source=ig & utm_medium=social & utm_campaign=<links|stories|direct|post> & utm_content=<detalhe>
# OFERTAS_ORGANICO: ofertas da Voomp criadas só para o orgânico (a Voomp não manda UTM no aviso de venda). Chave = id da oferta.
OFERTAS_ORGANICO = {}


def origem(v):
    """'orgânico · bio' | 'orgânico · stories' | 'orgânico · direct' | 'orgânico · outro' | 'anúncio' | 'sem origem'."""
    so = (v.get("utm_source") or v.get("src") or "").lower(); me = (v.get("utm_medium") or "").lower()
    ca = (v.get("utm_campaign") or "").lower(); co = (v.get("utm_content") or "").lower()
    if str(v.get("oferta") or "") in OFERTAS_ORGANICO:
        return "orgânico · " + OFERTAS_ORGANICO[str(v["oferta"])]
    if "link_in_bio" in co or ca == "links":
        return "orgânico · bio"
    if so in ("ig", "instagram") and (me in ("social", "organico", "orgânico", "") or ca in ("stories", "direct", "post")):
        return "orgânico · " + (ca if ca in ("stories", "direct") else "outro")
    if ca or co or so:
        return "anúncio"
    return "sem origem"


def normalizar(ev):
    if (ev.get("origem") or "") == "asaas": return normalizar_asaas(ev)
    corpo = ev.get("corpo") or {}
    f = achatar(corpo)
    # Greenn manda as UTMs como saleMetas: [{"meta_key": "utm_campaign", "meta_value": "..."}]
    for m in corpo.get("saleMetas") or []:
        if isinstance(m, dict) and m.get("meta_key"): f[str(m["meta_key"]).lower()] = m.get("meta_value")
    status = str(pegar(f, "currentstatus", "status","sale_status", "payment_status", "event", "evento", "type") or "").lower()
    # Greenn: currentStatus, sale.amount, sale.created_at, product.name, saleMetas (utm_*)
    data = str(pegar(f, "sale.created_at", "confirmed_at","paid_at", "approved_at", "approved_date", "data_aprovacao", "ordered_at", "created_at", "date", "data") or ev["recebido"])
    if etapa(status) == "paga":   # parcela da recorrência é criada antes e paga depois: vale o dia do pagamento (10/11/2026)
        data = str(pegar(f, "sale.paid_at", "currentsale.paid_at", "paid_at") or data)
    try:   # horário de Brasília (a Greenn manda em UTC; a Voomp já vem com -03:00)
        t = dt.datetime.fromisoformat(data.replace("Z", "+00:00")[:26] if "T" in data else data)
        if not t.tzinfo and (ev.get("origem") or "") == "greenn":   # Greenn manda sem fuso, em UTC (venda de 16/11 23h05 chegava como 17/11)
            t = t.replace(tzinfo=dt.timezone.utc)
        if t.tzinfo: data = t.astimezone(dt.timezone(dt.timedelta(hours=-3))).isoformat()
    except ValueError: pass
    valor = numero(pegar(f, "sale.amount", "sale.total", "payment.total", "amount", "total", "value", "valor", "price", "preco", "sale_amount"))
    return {
        "id": str(pegar(f, "sale_id", "transaction", "transaction_id", "id", "codigo", "code") or ev["recebido"]),
        "dia": data[:10] if data[:4].isdigit() else ev["recebido"][:10],
        "produto": ("pos-black" if ev.get("produto") == "pos" and "black" in str(pegar(f, "offer.name", "offer_name") or "").lower() else ev.get("produto") or ""),
        "plataforma": ev.get("origem") or "",
        "produto_voomp": str(pegar(f, "product_name", "produto", "product.name", "name_product", "offer_name") or ""),
        "status": status,
        "aprovada": etapa(status) == "paga",
        "estorno": etapa(status) == "estorno",
        "etapa": etapa(status),   # paga, aguardando, recusada, nao_paga, abandonado, estorno, outro
        "motivo": str(pegar(f, "refused_reason", "reason", "motivo", "status_reason", "error_message", "message") or ""),
        "valor": round(valor / 100 if valor > 50000 else valor, 2),  # alguns gateways mandam em centavos
        "metodo": str(pegar(f, "payment_method", "metodo", "method", "payment_type") or ""),
        "utm_campaign": str(pegar(f, "utm_campaign") or ""),
        "utm_content": str(pegar(f, "utm_content") or ""),
        "src": str(pegar(f, "src", "sck", "utm_source") or ""),
        "utm_source": str(pegar(f, "utm_source") or ""),
        "utm_medium": str(pegar(f, "utm_medium") or ""),
        "oferta": str(pegar(f, "sale.offer_id", "offer.id", "offer_id") or ""),
        "parcela": int(numero(pegar(f, "sale.current_charge", "currentsale.current_charge", "current_charge"))) or None,   # Voomp: 1 = venda nova
        "liquido": numero(pegar(f, "sale.seller_balance", "seller_balance", "liquid_total")),
        "recebido": ev["recebido"],
    }


