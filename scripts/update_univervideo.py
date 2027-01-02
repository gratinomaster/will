#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Atualiza a playlist Univervideo.m3u com os canais ao vivo da Univervideo.

Fontes oficiais usadas (nenhum link é inventado):
  1. Lista contínua      -> /streamingview/api/v1/live/stream/list?type=1
  2. Lista programada    -> /streamingview/api/v1/live/stream/list
  3. Detalhe do canal    -> /streamingview/api/v1/live/watch-stream/<slug>
  4. Páginas do site     -> /mediaview/api/v1/pagebuilder/menu?country=<ISO>
                            /mediaview/api/v1/pagebuilder/pages/<id>/rows
                            (todas as páginas: br-ao-vivo, us-lives,
                            europe-live, africa-live, asia-live,
                            live-events e en-vivo — a página de
                            transmissões da Argentina, cujo slug não
                            contém "live" —, mais as páginas Home e
                            Catálogo lidas como conferência; um mesmo
                            slug nunca é repetido; a página BR define a
                            ordem e a completude)
  5. Outros canais ao vivo -> /streamingview/api/v1/live (sessionList),
                             usado pela página Live do site (inclui canais
                             fora de /live/stream/list?type=1, como a Unifé
                             TV, e programas agendados ainda sem endereço,
                             como a Palavra Amiga (23h))
  6. Imagens oficiais    -> new_thumbnail_images da API, servidas por
                            https://prod-cdn.univervideo.com/ (usadas como tvg-logo)
  7. Arquivos do site    -> www.univervideo.com: página inicial
                            (window.__APP_CONFIG__ com o apiUrl), bundle
                            principal e chunks referenciados por ele, lidos
                            por confirm_site_api() só para confirmar que as
                            bases de API acima continuam sendo as que o site
                            usa (diagnóstico; nunca fatal).

Comportamento (regras obrigatórias):
  * Nunca grava uma playlist vazia.
  * A estrutura final é conferida antes de gravar (cabeçalho, par
    EXTINF↔URL, títulos e ausência de URLs duplicadas); havendo qualquer
    problema, o arquivo atual permanece intacto.
  * Se a API falhar, mantém a playlist atual intacta.
  * Canais existentes nunca são removidos por falha temporária.
  * Canais que vêm da grade oficial nunca são descartados por o link não
    responder num instante: o endereço é o do próprio site.
  * Uma entrada antiga só sai da playlist quando a descoberta oficial está
    completa e uma nova verificação (após pausa) confirma que o link não
    reproduz nada; o que ainda toca — ou cujo manifesto continua publicado
    (master HLS válido) — é preservado.
  * Falhas aparentemente transitórias (rede, 5xx, 429) recebem uma nova
    tentativa; canais da grade oficial nunca saem da playlist por falha
    temporária.
  * HTTP 400/401/403/405/451 no manifesto significa conteúdo indisponível
    no momento (ex.: "Content is unavailable" do Dacast, restrição
    geográfica ou autenticação), não link morto: o canal recebe nova
    tentativa e é preservado na playlist.
  * Nada é duplicado: uma entrada por URL normalizada. Canais distintos com
    o mesmo título oficial (ex.: "Terapia do Amor (20h)" em português,
    México e EUA) ficam em hosts diferentes e são todos mantidos; já o mesmo
    canal com endereço antigo e novo (mesmo host, ex.: ".../programas1712" e
    ".../programas1812") é uma única entrada, com o endereço oficial atual.
    Os nomes nunca são inventados.
  * O CMS republica um canal com sufixo numérico no slug quando o programa
    muda (ex.: morning-show-7-am -> morning-show-7-am-1). As duas
    publicações do mesmo programa viram uma única entrada — inclusive
    quando o logotipo muda a cada republicação, desde que os dois fluxos
    sejam o mesmo caminho com a data trocada
    (.../programas2312 -> .../programas2412); versões em outros idiomas
    (templo2312 x tsespanho2312) continuam em entradas distintas. Quando
    nenhuma está no ar, prevalece o endereço publicado hoje na página
    "Ao Vivo".
  * Itens das páginas regionais que não têm endereço HLS e não aparecem em
    nenhuma lista oficial são conteúdo sob demanda (filmes/séries listados
    junto com os ao vivo) e nunca entram na playlist nem herdam endereço de
    um canal pelo título.
  * Todo link vem de fonte oficial da Univervideo (watch-stream ou página
    "Ao Vivo") e é testado no servidor: manifesto, playlist de mídia com
    segmentos. Um fluxo com #EXT-X-ENDLIST não é transmissão ao vivo, mas é
    mantido quando é o endereço oficial do canal.
  * Programa oficial que ainda não publicou o endereço (ex.: Palavra Amiga
    (23h)) reaproveita o endereço oficial já registrado na playlist — busca
    por título ou logotipo oficial, só quando única. Nada é inventado.
  * Endereço publicado com erro de digitação no CMS (ex.: ".../master.m3u88")
    só é substituído pela variante corrigida se ela responder como fluxo HLS
    ao vivo; havendo dúvida, permanece o endereço oficial do site.
  * Quando dois programas oficiais ocupam o mesmo fluxo, fica uma entrada por
    URL com o nome do programa mais próximo do momento atual (horário oficial
    de exibição).
  * Programas agendados ainda fora do horário (HTTP 404/410 ou master sem
    playlist de mídia) continuam na playlist com o endereço oficial do site,
    para funcionarem na hora da exibição.
  * URLs antigas de canais já existentes são atualizadas para o endereço
    oficial atual quando a antiga deixa de responder (ex.: URLs com data).
  * Endereço oficial antigo de um canal que já é publicado em outro lugar
    (ex.: "Live FJU (16h)" saiu de .../2098925/podcast e passou a usar
    .../20005656/podcast) é absorvido — o canal continua na playlist, com o
    endereço atual —, e só quando a descoberta oficial está completa, o
    endereço antigo não é publicado por nenhuma fonte, existe exatamente uma
    outra entrada com o mesmo título oficial, nada reproduz nele agora e o
    master continua publicado mas sem atualização há 7 dias ou mais
    (prova de abandono, não de falha temporária).
  * Cada tvg-logo é uma imagem oficial da API, verificada antes de ser gravada.
  * Escrito apenas com a biblioteca padrão do Python (roda no GitHub Actions).

Uso:
  python3 scripts/update_univervideo.py                # atualiza a playlist
  python3 scripts/update_univervideo.py --dry-run      # só mostra o resultado
  python3 scripts/update_univervideo.py --verbose      # detalha cada canal
  python3 scripts/update_univervideo.py --verify-only  # testa a playlist atual
"""

from __future__ import annotations

import argparse
import email.utils
import json
import os
import re
import socket
import ssl
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

API_BASE = "https://prodapi.univervideo.com"
STREAM_LIST_URL = f"{API_BASE}/streamingview/api/v1/live/stream/list"
LIVE_SESSIONS_URL = f"{API_BASE}/streamingview/api/v1/live"
WATCH_STREAM_URL = f"{API_BASE}/streamingview/api/v1/live/watch-stream/{{slug}}"
MEDIA_BASE = f"{API_BASE}/mediaview/api/v1"
CDN_BASE = "https://prod-cdn.univervideo.com/"

SITE_URL = "https://www.univervideo.com"
DEFAULT_PLAYLIST = Path(__file__).resolve().parent.parent / "Univervideo.m3u"

# 8 MB: as páginas Home do site devolvem até ~1,4 MB de JSON por chamada e
# uma resposta truncada quebraria a leitura das fileiras.
MAX_BODY_BYTES = 8 * 1024 * 1024
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}

# Status que um CDN devolve quando o conteúdo existe, mas não está
# disponível *neste momento* — ex.: "Content is unavailable" do Dacast
# (canal fora do ar), restrição geográfica (403) ou exigência de
# autenticação. Não é um link morto: o canal é preservado na playlist e
# ganha nova tentativa, conforme as regras de não remover canais por
# indisponibilidade momentânea.
UNAVAILABLE_STATUS = {400, 401, 403, 405, 451}

# Confirmação das bases de API no bundle do site (diagnóstico): quantos
# arquivos JS referenciados pelo bundle principal são lidos, no máximo,
# antes de desistir de localizar as rotas (o Angular divide o código em
# dezenas de chunks).
SITE_BUNDLE_SCAN_LIMIT = 60

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
    "Referer": f"{SITE_URL}/",
    "Origin": SITE_URL,
}


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------


@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes
    # URL final após redirecionamentos (o HLS pode usar caminhos relativos
    # ao endereço de destino, ex.: view.dacast.com -> cloudfront).
    url: str = ""


@dataclass
class ValidationResult:
    ok: bool            # é um manifesto HLS?
    live: bool          # é transmissão ao vivo (playlist aberta)?
    detail: str
    definitive: bool = False
    # True quando a falha parece temporária (rede, 5xx, 429...): nesse caso
    # o canal recebe uma nova tentativa antes de ficar fora da playlist.
    transient: bool = False
    # True quando o servidor respondeu, mas o fluxo ainda não está publicado
    # (HTTP 404/410 ou manifesto sem playlist de mídia utilizável): típico de
    # programa agendado fora do horário de exibição.
    offair: bool = False
    url_checked: str = ""
    # True quando o endereço respondeu com um manifesto HLS válido (#EXTM3U).
    # Diferente de `playable`, isso não significa que há sinal agora: um
    # programa fora do horário devolve o master com as variantes em 404.
    # Serve para a poda não apagar um canal cujo fluxo continua publicado e
    # volta a tocar na hora da exibição (ex.: versões em outro idioma).
    master_ok: bool = False
    # True quando o endereço entrega uma playlist de mídia com segmentos —
    # vivo ou já gravado. Diferente de `ok`, um registro encerrado
    # (#EXT-X-ENDLIST) continua *reproduzível* e por isso não pode ser
    # descartado como link morto (regra: preservar o que ainda funciona).
    playable: bool = False
    # Última atualização do manifesto master (header Last-Modified). Um valor
    # antigo indica que o encoder parou de publicar aquele endereço há dias —
    # endereço abandonado, e não indisponibilidade momentânea.
    last_modified: str = ""


@dataclass
class Channel:
    title: str
    url: str
    slug: str = ""
    source: str = "api"          # api | pagebuilder | scheduled | preserved
    scheduled: bool = False
    # Horário oficial da exibição (watch-stream devolve UTC, a página "Ao
    # Vivo" devolve o horário local gravado como Z). Vazio para canais 24h.
    schedule_at: str = ""
    order: int = 10**9
    verified: bool = False
    live: bool = False
    validation_detail: str = ""
    validation_transient: bool = False
    validation_offair: bool = False
    # O endereço ainda entrega algo reproduzível (mesmo que gravado)?
    validation_playable: bool = False
    extra: dict[str, Any] = field(default_factory=dict)
    # Atributos EXTINF preservados (tvg-id, tvg-logo, group-title, ...).
    attrs: dict[str, str] = field(default_factory=dict)
    # URLs oficiais absorvidas nesta mesclagem (ex.: duas publicações do
    # mesmo programa com a data trocada no caminho). Usadas só no diagnóstico
    # de cobertura, para não acusar um canal oficial como ausente quando ele
    # foi unido à entrada atual do mesmo fluxo.
    aliases: set[str] = field(default_factory=set)

    def key(self) -> str:
        return normalize_name(self.title)

    @property
    def logo(self) -> str:
        return self.attrs.get("tvg-logo", "").strip()


class FetchError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


def log(message: str) -> None:
    print(message, flush=True)


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def normalize_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    try:
        parts = urllib.parse.urlsplit(value)
        if not parts.scheme or not parts.netloc:
            return value.casefold()
        return urllib.parse.urlunsplit(
            (
                parts.scheme.casefold(),
                parts.netloc.casefold(),
                parts.path,
                parts.query,
                "",
            )
        )
    except ValueError:
        return value.casefold()


def url_host(value: str) -> str:
    """Host (domínio) de uma URL, em minúsculas; "" quando não há."""
    try:
        parts = urllib.parse.urlsplit((value or "").strip())
    except ValueError:
        return ""
    return (parts.hostname or "").casefold()


def same_dated_stream(left: str, right: str) -> bool:
    """Os dois endereços são o mesmo fluxo publicado com data diferente?

    Quando o CMS republica o mesmo programa para outro dia, o caminho do
    manifesto muda só nos dígitos (data), com o restante idêntico — caso real
    de "Fala Que Eu Te Escuto (0h45)": ``.../programas2312/master.m3u8`` (hoje)
    e ``.../programas2412/master.m3u8`` (amanhã), slugs
    ``speak-im-listening-1245-am`` e ``speak-im-listening-1245-am-1``.

    Versões em outros idiomas do mesmo programa usam nomes de fluxo
    diferentes (``templo2312`` x ``tsespanho2312``, ambos com o slug base
    ``study-of-the-word-of-god-8-pm`` e o mesmo título oficial) e por isso
    nunca são unidas por esta regra.
    """
    try:
        left_parts = urllib.parse.urlsplit((left or "").strip())
        right_parts = urllib.parse.urlsplit((right or "").strip())
    except ValueError:
        return False
    if (left_parts.hostname or "").casefold() != (right_parts.hostname or "").casefold():
        return False
    left_path = left_parts.path
    right_path = right_parts.path
    if not left_path or not right_path:
        return False
    if left_path == right_path:
        return True
    digits = re.compile(r"\d+")
    return digits.sub("#", left_path) == digits.sub("#", right_path)


def stream_path_signature(url: str) -> str:
    """Caminho do fluxo sem host e sem o identificador numérico do live.

    O CMS já migrou um canal para outro host de CDN mantendo o mesmo caminho
    (ex.: ``index.akamaized.net/hls/live/2098925/meditacao/playlist.m3u8`` ->
    ``meditacao.akamaized.net/hls/live/20007904/meditacao/playlist.m3u8``).
    Ignorar o host e o número do live permite reconhecer que é o mesmo canal
    e substituir o endereço antigo em vez de duplicá-lo na playlist.
    """
    try:
        path = urllib.parse.urlsplit((url or "").strip()).path
    except ValueError:
        return ""
    path = re.sub(r"^/(?:hls/)?live/\d+/", "/", path, flags=re.IGNORECASE)
    path = re.sub(r"/+", "/", path)
    return path if path not in ("", "/") else ""


def clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.replace("\ufeff", "").split()).strip()


def parse_schedule(value: str) -> datetime | None:
    """Converte o horário oficial de exibição em datetime (UTC).

    A API devolve tanto "...Z" (watch-stream, UTC real) quanto horário local
    gravado como Z (página "Ao Vivo"). Datas sem fuso são assumidas em UTC;
    serve apenas para ordenar programas que compartilham o mesmo fluxo.
    """
    text = clean_text(value)
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def decode_body(body: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return body.decode(encoding)
        except UnicodeDecodeError:
            continue
    return body.decode("utf-8", "replace")


def extract_logo(item: dict[str, Any]) -> str:
    """Extrai a imagem oficial do canal a partir dos dados da API.

    A API devolve caminhos relativos (ex.: gudsho-upload-new_thumbnail_images/
    .../arquivo.jpg); o CDN oficial do site é https://prod-cdn.univervideo.com/.
    Nada é inventado: se a API não trouxer imagem, retorna vazio.
    """
    images = item.get("new_thumbnail_images")
    if isinstance(images, dict):
        for fmt in ("default", "webp"):
            variant = images.get(fmt)
            if not isinstance(variant, dict):
                continue
            # "to" é a imagem original (JPEG/PNG); as demais são recortes.
            for name in ("to", "tv", "tl", "tc", "tm", "ts", "tp", "ta"):
                path = clean_text(variant.get(name))
                if path:
                    if path.casefold().startswith(("http://", "https://")):
                        return path
                    return urllib.parse.urljoin(CDN_BASE, path.lstrip("/"))

    path = clean_text(item.get("thumbnail"))
    if path:
        if path.casefold().startswith(("http://", "https://")):
            return path
        return urllib.parse.urljoin(CDN_BASE, path.lstrip("/"))
    return ""


def looks_like_image(body: bytes) -> bool:
    if body.startswith(b"\xff\xd8\xff"):
        return True
    if body.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if body.startswith(b"GIF87a") or body.startswith(b"GIF89a"):
        return True
    if len(body) >= 12 and body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return True
    if b"ftypavif" in body[:64]:
        return True
    return False


def validate_image(url: str, timeout: float) -> tuple[bool, bool]:
    """Confirma que o tvg-logo responde e é realmente uma imagem.

    Alguns CDNs devolvem "application/octet-stream"; por isso a verificação
    também aceita a assinatura binária do formato (JPEG, PNG, GIF, WEBP, AVIF).

    Retorna (é_imagem, falha_temporária). A segunda indica que a falha foi de
    rede/servidor (não prova que a imagem esteja errada), permitindo manter o
    logo oficial em vez de removê-lo por um problema momentâneo.
    """
    if not url.casefold().startswith(("http://", "https://")):
        return False, False
    try:
        response = http_get(
            url,
            timeout=min(timeout, 15.0),
            retries=1,
            headers={"Accept": "image/*", "Range": "bytes=0-8191"},
        )
    except FetchError:
        return False, True
    if response.status in RETRYABLE_STATUS or response.status >= 500:
        return False, True
    if response.status not in (200, 206):
        return False, False
    content_type = response.headers.get("content-type", "").casefold()
    if content_type.startswith("image/"):
        return True, False
    return looks_like_image(response.body), False


EXTINF_RE = re.compile(
    r'^\s*(?P<duration>-?\d+(?:\.\d+)?)\s*'
    r'(?P<attrs>(?:[A-Za-z0-9_-]+="[^"]*"\s*)*)'
    r',(?P<title>.*)$'
)
ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


def parse_extinf(value: str) -> tuple[dict[str, str], str]:
    """Lê duração/atributos/título de uma linha #EXTINF."""
    match = EXTINF_RE.match(value.strip())
    if not match:
        # Compatibilidade com playlists antigas sem atributos.
        if "," in value:
            return {}, value.split(",", 1)[1].strip()
        return {}, ""
    attrs = {name: val for name, val in ATTR_RE.findall(match.group("attrs"))}
    return attrs, match.group("title").strip()


def format_extinf(channel: "Channel", title: str) -> str:
    """Monta o #EXTINF preservando atributos e garantindo tvg-logo."""
    attrs = dict(channel.attrs)
    # Ordem estável e legível no arquivo final.
    ordered: list[tuple[str, str]] = []
    for name in ("tvg-id", "tvg-logo", "group-title"):
        value = clean_text(attrs.pop(name, ""))
        if value:
            ordered.append((name, value))
    for name in sorted(attrs):
        value = clean_text(attrs[name])
        if value:
            ordered.append((name, value))

    pieces = []
    for name, value in ordered:
        value = value.replace('"', "'").replace("\r", " ").replace("\n", " ")
        pieces.append(f'{name}="{value}"')
    suffix = (" " + " ".join(pieces)) if pieces else ""
    return f"#EXTINF:-1{suffix},{title}"


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def http_get(
    url: str,
    timeout: float = 20.0,
    retries: int = 2,
    headers: dict[str, str] | None = None,
) -> HttpResponse:
    request_headers = dict(DEFAULT_HEADERS)
    if headers:
        request_headers.update(headers)
    # Evita respostas comprimidas que o urllib não descompactaria sozinho.
    request_headers.setdefault("Accept-Encoding", "identity")

    last_error: Exception | None = None

    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers=request_headers)
            context = ssl.create_default_context()
            with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
                body = response.read(MAX_BODY_BYTES)
                return HttpResponse(
                    status=int(response.status),
                    headers={k.lower(): v for k, v in response.headers.items()},
                    body=body,
                    url=str(response.geturl() or url),
                )
        except urllib.error.HTTPError as exc:
            body = b""
            try:
                body = exc.read(MAX_BODY_BYTES)
            except Exception:
                pass
            if exc.code in RETRYABLE_STATUS and attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue
            return HttpResponse(
                status=int(exc.code),
                headers={k.lower(): v for k, v in (exc.headers or {}).items()},
                body=body,
                url=str(exc.geturl() or url),
            )
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(1.0 * (attempt + 1))
                continue

    raise FetchError(f"falha de rede em {url}: {last_error}")


def get_json(
    url: str,
    timeout: float = 20.0,
    retries: int = 2,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    response = http_get(url, timeout=timeout, retries=retries, headers=headers)
    if response.status != 200:
        # A API devolve o motivo no corpo (ex.: HTTP 406 com "This content is
        # currently unavailable or private." para programa fora do horário).
        # Repassar a mensagem deixa o aviso diagnóstico útil sem repetir
        # consultas só para descobrir por que o endereço não respondeu.
        message = ""
        try:
            payload = json.loads(decode_body(response.body))
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            payload = None
        if isinstance(payload, dict):
            message = clean_text(payload.get("message"))
        reason = f" ({message})" if message else ""
        raise FetchError(f"HTTP {response.status}{reason} em {url}")
    text = decode_body(response.body)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise FetchError(f"JSON inválido em {url}: {exc}") from exc
    if not isinstance(data, dict):
        raise FetchError(f"resposta inesperada em {url}")
    return data


API_HEADERS = {"x-language-code": "pt", "x-request-type": "web"}

# Países consultados no page builder para localizar *todas* as páginas
# "Ao Vivo" do site. O menu é devolvido por região (Brazil, USA and MX,
# GLOBAL, Europe, American Spanish, Africa, Asia), então um país de cada
# região já bastaria; vários são usados por região para que uma região nova
# — ou uma página adicional, como "live-events" — não passe despercebida.
# Os pedidos são deduplicados por pageId: uma mesma página nunca é lida
# duas vezes.
MENU_COUNTRIES = (
    "BR",
    "PT",
    "MX",
    "US",
    "CA",
    "AU",
    "GB",
    "ES",
    "FR",
    "IT",
    "DE",
    "NL",
    "AR",
    "AO",
    "MZ",
    "CV",
    "NG",
    "ZA",
    "IN",
    "PH",
    "JP",
    "CN",
    "TL",
)


# ---------------------------------------------------------------------------
# Descoberta de canais
# ---------------------------------------------------------------------------


def fetch_stream_list(stream_type: int | None, timeout: float, max_pages: int = 20) -> list[dict[str, Any]]:
    """Percorre /live/stream/list (com ou sem o parâmetro type)."""
    items: list[dict[str, Any]] = []
    page = 1
    seen_pages: set[int] = set()

    while page and page not in seen_pages and len(seen_pages) < max_pages:
        seen_pages.add(page)
        url = f"{STREAM_LIST_URL}?page={page}&limit=100"
        if stream_type is not None:
            url += f"&type={stream_type}"
        data = get_json(url, timeout=timeout, headers=API_HEADERS)
        response = data.get("response")
        if not isinstance(response, dict):
            raise FetchError("resposta da API sem o objeto 'response'")

        page_items = response.get("data")
        if not isinstance(page_items, list):
            page_items = []
        items.extend(item for item in page_items if isinstance(item, dict))

        next_page = response.get("next")
        if next_page in (None, "", 0, "0"):
            break
        try:
            page = int(next_page)
        except (TypeError, ValueError):
            break

    return items


def fetch_live_sessions(timeout: float, max_pages: int = 20) -> list[dict[str, Any]]:
    """Percorre /live (sessionList), a lista de "outros canais" da página Live.

    O endpoint é o mesmo usado pelo componente Live do site (listSessions) e
    traz canais oficiais que não aparecem em /live/stream/list?type=1 — por
    exemplo a Unifé TV (geo-restrita, mas com HLS público no CDN).
    """
    items: list[dict[str, Any]] = []
    page = 1
    seen_pages: set[int] = set()

    while page and page not in seen_pages and len(seen_pages) < max_pages:
        seen_pages.add(page)
        url = f"{LIVE_SESSIONS_URL}?page={page}&limit=100"
        data = get_json(url, timeout=timeout, headers=API_HEADERS)
        response = data.get("response")
        if not isinstance(response, dict):
            raise FetchError("resposta da API sem o objeto 'response'")

        page_items = response.get("data")
        if isinstance(page_items, list):
            items.extend(item for item in page_items if isinstance(item, dict))

        next_page = response.get("next")
        if next_page in (None, "", 0, "0"):
            break
        try:
            page = int(next_page)
        except (TypeError, ValueError):
            break

    return items


def fetch_watch_stream(slug: str, timeout: float) -> dict[str, Any]:
    """Fonte mais confiável de título e URL de um canal individual."""
    url = WATCH_STREAM_URL.format(slug=urllib.parse.quote(slug, safe=""))
    data = get_json(url, timeout=timeout, headers=API_HEADERS)
    response = data.get("response")
    if not isinstance(response, dict):
        raise FetchError(f"resposta inválida em {url}")
    return response


def is_live_page(slug: str, name: str = "") -> bool:
    """Detecta as páginas "Ao Vivo" do page builder.

    Cobre os endereços conhecidos do site — ``br-ao-vivo``, ``us-lives``,
    ``europe-live``, ``africa-live``, ``asia-live`` e ``live-events`` — e
    também a página da Argentina, cujo slug é ``en-vivo`` (nome "En Vivo") e
    que não contém a palavra "live". Por isso o nome da página também entra
    na comparação: sem ele, a página argentina de transmissões ao vivo
    ficaria de fora da descoberta.
    """
    value = f"{slug or ''} {name or ''}".casefold()
    return "live" in value or "vivo" in value


def fetch_site_pages(timeout: float) -> list[tuple[str, str, str, str, bool]]:
    """Lista (pageId, país, slug, nome, é_ao_vivo) de todas as páginas do site.

    As páginas "Ao Vivo" de todas as regiões (``br-ao-vivo``, ``us-lives``,
    ``europe-live``, ``africa-live``, ``asia-live``, ``live-events`` e
    ``en-vivo``) vêm primeiro: elas definem a ordem exibida no site e a
    completitude da descoberta. Depois vêm as demais páginas (Home,
    Catálogo), que publicam fileiras como "Ao vivo" e "Free Live Channels
    24h" e funcionam como conferência de que nenhum canal oficial — inclusive
    o que só aparece na página inicial de uma região — fique de fora.

    Uma falha só gera aviso: a página BR continua sendo a fonte principal e
    a única que conta para a verificação de completude.
    """
    live_pages: list[tuple[str, str, str, str, bool]] = []
    other_pages: list[tuple[str, str, str, str, bool]] = []
    seen: set[str] = set()
    failed: list[str] = []
    for country in MENU_COUNTRIES:
        try:
            menu = get_json(
                f"{MEDIA_BASE}/pagebuilder/menu?country={country}&lang=pt",
                timeout=timeout,
                headers=API_HEADERS,
            )
        except FetchError:
            # Região indisponível agora: não interrompe a descoberta das
            # demais e não polui o log com um aviso por país.
            failed.append(country)
            continue
        labels = (menu.get("response") or {}).get("labels") or []
        for label in labels:
            if not isinstance(label, dict):
                continue
            page = label.get("page") or {}
            page_id = clean_text(page.get("pageId"))
            slug = clean_text(page.get("slug"))
            name = clean_text(page.get("pageName"))
            if not page_id or page_id in seen:
                continue
            seen.add(page_id)
            entry = (page_id, country, slug, name, is_live_page(slug, name))
            (live_pages if entry[4] else other_pages).append(entry)
    if failed:
        log(
            "AVISO: menus do page builder indisponíveis para: "
            + ", ".join(failed)
        )
    if not live_pages:
        log("AVISO: nenhuma página Ao Vivo encontrada no page builder.")
    return live_pages + other_pages


ROWS_PAGE_LIMIT = 50
ROW_ITEMS_LIMIT = 50
MAX_ROW_PAGES = 50


def rows_url(page_id: str, country: str, page: int, inside_page: int = 1) -> str:
    """URL paginada do endpoint de fileiras do page builder."""
    return (
        f"{MEDIA_BASE}/pagebuilder/pages/{urllib.parse.quote(page_id)}/rows"
        f"?page={page}&limit={ROWS_PAGE_LIMIT}"
        f"&inside_page={inside_page}&inside_limit={ROW_ITEMS_LIMIT}"
        f"&country={country}"
    )


def row_total_pages(row: dict[str, Any]) -> int:
    """Quantas páginas de itens a fileira declara (totalPages)."""
    try:
        value = int(row.get("totalPages") or 1)
    except (TypeError, ValueError):
        return 1
    return max(1, min(value, MAX_ROW_PAGES))


def item_key(item: dict[str, Any]) -> str:
    """Identidade de um item da fileira para não repetir entradas."""
    return (
        clean_text(item.get("_id"))
        or normalize_url(
            clean_text(item.get("hls_url") or item.get("hls_playlist_url"))
        )
        or clean_text(item.get("slug"))
        or clean_text(item.get("title"))
    )


def merge_row_items(target: dict[str, Any], source: dict[str, Any]) -> None:
    """Acrescenta ao fim da fileira os itens das páginas seguintes.

    A API devolve ``inside_limit`` itens por fileira e um ``totalPages``
    próprio para cada uma: sem esta leitura, uma fileira com mais de 50
    canais (ex.: a de idiomas) ficaria truncada.
    """
    items = target.get("data")
    if not isinstance(items, list):
        items = []
        target["data"] = items
    known = {item_key(entry) for entry in items if isinstance(entry, dict)}
    for entry in source.get("data") or []:
        if not isinstance(entry, dict):
            continue
        key = item_key(entry)
        if key and key in known:
            continue
        if key:
            known.add(key)
        items.append(entry)


def fetch_page_rows(
    page_id: str, country: str, timeout: float
) -> tuple[list[dict[str, Any]], bool]:
    """Lê as fileiras de uma página do page builder (todas as páginas de itens).

    A paginação é dupla: ``page`` varre as fileiras e ``inside_page`` varre
    os itens de cada fileira. Retorna (fileiras, leitura_completa). Falhas
    nunca interrompem a atualização: a chamada registra o aviso e devolve o
    que já leu.
    """
    rows: list[dict[str, Any]] = []
    page = 1
    seen_pages: set[int] = set()
    complete = True
    while page and page not in seen_pages and len(seen_pages) < 20:
        seen_pages.add(page)
        try:
            rows_data = get_json(
                rows_url(page_id, country, page), timeout=timeout, headers=API_HEADERS
            )
        except (FetchError, ValueError, TypeError) as exc:
            log(f"AVISO: não foi possível ler a página {page_id} ({country}): {exc}")
            return rows, False
        rows_response = rows_data.get("response") or {}
        page_rows = rows_response.get("data")
        if not isinstance(page_rows, list):
            page_rows = []
        batch = [item for item in page_rows if isinstance(item, dict)]
        rows.extend(batch)

        # Itens além do primeiro bloco de cada fileira (inside_page).
        inside_total = max([row_total_pages(item) for item in batch] or [1])
        inside = 2
        seen_inside: set[int] = set()
        while (
            inside <= inside_total
            and inside not in seen_inside
            and len(seen_inside) < MAX_ROW_PAGES
        ):
            seen_inside.add(inside)
            try:
                extra_data = get_json(
                    rows_url(page_id, country, page, inside),
                    timeout=timeout,
                    headers=API_HEADERS,
                )
            except (FetchError, ValueError, TypeError) as exc:
                log(
                    f"AVISO: itens truncados na página {page_id} ({country}), "
                    f"bloco {inside}: {exc}"
                )
                complete = False
                break
            extra_rows = (extra_data.get("response") or {}).get("data")
            if not isinstance(extra_rows, list):
                break
            for index, extra in enumerate(extra_rows):
                if not isinstance(extra, dict):
                    continue
                extra_id = clean_text(extra.get("_id"))
                target = next(
                    (
                        row
                        for row in batch
                        if extra_id and clean_text(row.get("_id")) == extra_id
                    ),
                    None,
                )
                if target is None and 0 <= index < len(batch):
                    if clean_text(batch[index].get("title")) == clean_text(
                        extra.get("title")
                    ):
                        target = batch[index]
                if target is not None:
                    merge_row_items(target, extra)
            inside += 1

        next_page = rows_response.get("next")
        if next_page in (None, "", 0, "0"):
            break
        try:
            page = int(next_page)
        except (TypeError, ValueError):
            break
    return rows, bool(rows) and complete


def fetch_pagebuilder(timeout: float) -> tuple[list[Channel], dict[str, int], bool]:
    """Lê as páginas oficiais do site (Ao Vivo de todas as regiões + demais).

    Retorna (canais na ordem exibida no site, ordem por slug, leitura_completa).

    As páginas "Ao Vivo" (``br-ao-vivo``, ``us-lives``, ``europe-live``,
    ``africa-live``, ``asia-live``, ``live-events`` e ``en-vivo``) são lidas
    primeiro e definem a ordem exibida no site; a página BR é a principal e
    a única que conta para a completude. As demais páginas do site (Home,
    Catálogo) vêm em seguida como conferência: elas publicam fileiras como
    "Ao vivo" e "Free Live Channels 24h" e só contribuem com itens que
    publicam endereço HLS — conteúdo sob demanda nunca entra.

    Um mesmo slug nunca é repetido (a primeira ocorrência prevalece) e as
    falhas aqui nunca impedem a atualização.
    """
    channels: list[Channel] = []
    order_by_slug: dict[str, int] = {}
    completed = False

    pages = fetch_site_pages(timeout)
    live_pages = [item for item in pages if item[4]]
    primary = next(
        (item for item in pages if item[2] == "br-ao-vivo"),
        live_pages[0] if live_pages else None,
    )
    if primary is None:
        log("AVISO: página Ao Vivo não encontrada no page builder.")
        return channels, order_by_slug, completed

    position = 0
    for page_id, country, page_slug, page_name, is_live in pages:
        rows, rows_ok = fetch_page_rows(page_id, country, timeout)
        if page_id == primary[0]:
            completed = rows_ok
        elif not rows_ok:
            log(
                f"AVISO: página {page_slug or page_name} ({country}) não pôde "
                "ser lida por completo."
            )
        # Só a página principal (br-ao-vivo) vale como "página Ao Vivo" no
        # desempate; as demais — outras regiões e páginas auxiliares — podem
        # trazer o título em outro idioma.
        regional = page_slug != primary[2]
        for row in rows:
            if not isinstance(row, dict):
                continue
            for item in row.get("data") or []:
                if not isinstance(item, dict):
                    continue
                slug = clean_text(item.get("slug"))
                title = clean_text(item.get("title"))
                stream_url = clean_text(item.get("hls_url") or item.get("hls_playlist_url"))
                if not slug or not title or slug in order_by_slug:
                    continue
                if not is_live and not stream_url:
                    # Página auxiliar (Home/Catálogo) sem endereço HLS
                    # publicado: é conteúdo sob demanda, não transmissão.
                    continue
                channel = Channel(
                    title=title,
                    url=stream_url,
                    slug=slug,
                    source="pagebuilder",
                    scheduled=bool(item.get("is_scheduled")),
                    schedule_at=clean_text(
                        item.get("schedule_at") or item.get("scheduled_Date")
                    ),
                    order=position,
                )
                logo = extract_logo(item)
                if logo:
                    channel.attrs["tvg-logo"] = logo
                channel.extra["row"] = clean_text(row.get("title"))
                channel.extra["page"] = page_slug or page_name
                if is_live:
                    # Marcado como presente na página "Ao Vivo" atual do site:
                    # serve de desempate quando o mesmo canal é publicado em
                    # dois endereços oficiais (ex.: o slug antigo e o
                    # republicado com sufixo numérico).
                    channel.extra["on_page"] = True
                if regional:
                    # Página de outra região: o título vem no idioma do país
                    # (ex.: "Fasting Channel"); build_channel prefere o título
                    # oficial em pt quando a API o traz.
                    channel.extra["regional"] = True
                channels.append(channel)
                order_by_slug[slug] = position
                position += 1

    return channels, order_by_slug, completed


def fetch_watch_cached(
    slug: str,
    cache: dict[str, dict[str, Any] | None],
    timeout: float,
) -> dict[str, Any] | None:
    """Consulta o detalhe individual do canal uma única vez por execução."""
    if slug in cache:
        return cache[slug]
    try:
        details = fetch_watch_stream(slug, timeout)
    except FetchError as exc:
        log(f"AVISO: detalhe de {slug} indisponível: {exc}")
        details = None
    cache[slug] = details
    return details


def remember_list_item(item: dict[str, Any], info: dict[str, dict[str, str]]) -> None:
    """Guarda título/URL/logo/horário devolvidos por /live/stream/list."""
    slug = clean_text(item.get("slug"))
    if not slug:
        return
    entry = info.setdefault(slug, {})

    title = clean_text(item.get("title"))
    if title and not entry.get("title"):
        entry["title"] = title

    url = clean_text(item.get("hls_url") or item.get("hls_playlist_url"))
    if url and not entry.get("url"):
        entry["url"] = url

    logo = extract_logo(item)
    if logo and not entry.get("logo"):
        entry["logo"] = logo

    if item.get("is_scheduled") is True or item.get("scheduled") is True:
        entry["scheduled"] = "1"

    # Programas como "Palavra Amiga (23h)" chegam com is_scheduled=false e sem
    # horário, mas a descrição oficial diz "A transmissão iniciará às 23h": é
    # um programa agendado, não um canal 24h fora do ar.
    description = clean_text(item.get("description")).casefold()
    if "iniciar" in description:
        entry["scheduled"] = "1"

    if not entry.get("schedule_at"):
        entry["schedule_at"] = clean_text(
            item.get("schedule_at") or item.get("scheduled_Date")
        )


def find_previous_by_identity(
    title: str,
    logo: str,
    previous_by_title: dict[str, Channel] | None,
    previous_by_logo: dict[str, Channel] | None,
) -> Channel | None:
    """Localiza na playlist atual o registro anterior do mesmo canal.

    A correspondência usa o título oficial ou o logotipo oficial (quando o
    título é ambíguo). Só devolve um registro quando ele é único, para nunca
    herdar o endereço de outro canal.
    """
    key = normalize_name(title)
    if key and previous_by_title:
        candidate = previous_by_title.get(key)
        if candidate is not None:
            return candidate
    logo_key = normalize_url(logo)
    if logo_key and previous_by_logo:
        candidate = previous_by_logo.get(logo_key)
        if candidate is not None:
            return candidate
    return None


def build_channel(
    slug: str,
    *,
    timeout: float,
    pagebuilder_by_slug: dict[str, Channel],
    cache: dict[str, dict[str, Any] | None],
    info: dict[str, dict[str, str]],
    fallback_order: int,
    previous_by_title: dict[str, Channel] | None = None,
    previous_by_logo: dict[str, Channel] | None = None,
) -> Channel | None:
    """Monta um canal unindo watch-stream, página "Ao Vivo" e listas da API.

    Prioridade do endereço HLS: watch-stream (muda conforme o programa entra
    no ar) e, quando ele não traz endereço — caso dos programas agendados
    fora do horário — a URL oficial exibida na página "Ao Vivo".

    Quando nenhuma fonte oficial traz endereço agora (programa que ainda vai
    ao ar, ex.: "Palavra Amiga (23h)"), reaproveita o endereço oficial já
    registrado na playlist — correspondendo pelo título ou pelo logotipo
    oficial. Nunca é gerado um endereço novo.
    """
    local = pagebuilder_by_slug.get(slug)
    listed = info.get(slug, {})
    details = fetch_watch_cached(slug, cache, timeout)

    title = ""
    stream_url = ""
    logo = ""
    schedule_at = ""
    scheduled = listed.get("scheduled") == "1"

    if details:
        title = clean_text(details.get("title"))
        stream_url = clean_text(
            details.get("hls_url") or details.get("hls_playlist_url")
        )
        logo = extract_logo(details)
        schedule_at = clean_text(details.get("schedule_at"))
        if details.get("scheduled") is True:
            scheduled = True

    if local is not None:
        if not title:
            # Página de outra região (ex.: us-lives) traz o título no idioma
            # do país; quando a lista oficial da API em pt o conhece, ele é
            # preferido. Nada é inventado: ambos são títulos oficiais.
            if local.extra.get("regional") and listed.get("title"):
                title = listed["title"]
            else:
                title = local.title
        if not stream_url:
            stream_url = local.url
        if not logo:
            logo = local.logo
        if not schedule_at:
            schedule_at = local.extra.get("schedule_at", "")
        if local.scheduled:
            scheduled = True

    if not title:
        title = listed.get("title", "")
    if not stream_url:
        stream_url = listed.get("url", "")
    if not logo:
        logo = listed.get("logo", "")
    if not schedule_at:
        schedule_at = listed.get("schedule_at", "")

    if not stream_url:
        previous = find_previous_by_identity(
            title, logo, previous_by_title, previous_by_logo
        )
        if previous is None or not previous.url:
            log(f"AVISO: canal {slug} sem endereço HLS em nenhuma fonte oficial.")
            return None
        stream_url = previous.url
        title = title or previous.title
        logo = logo or previous.logo
        scheduled = scheduled or previous.scheduled
        schedule_at = schedule_at or previous.schedule_at
        log(
            f"  [REUSO] {title or slug}: sem endereço HLS na API agora; "
            "usando o endereço oficial já registrado na playlist."
        )

    channel = Channel(
        title=title or slug,
        url=stream_url,
        slug=slug,
        source="api",
        scheduled=scheduled,
        schedule_at=schedule_at,
        order=local.order if local is not None else fallback_order,
    )
    if logo:
        channel.attrs["tvg-logo"] = logo
    if local is not None and local.extra.get("row"):
        channel.extra["row"] = local.extra["row"]
    if local is not None and local.extra.get("on_page"):
        channel.extra["on_page"] = True
    return channel


def build_identity_indexes(
    existing: list[Channel],
) -> tuple[dict[str, Channel], dict[str, Channel]]:
    """Índices da playlist atual por título oficial e por logotipo oficial.

    Só entram registros com chave única: um título repetido (ex.: três
    "Terapia do Amor (20h)") não pode ser usado para herdar endereço.
    """
    by_title: dict[str, Channel] = {}
    title_count: dict[str, int] = {}
    by_logo: dict[str, Channel] = {}
    logo_count: dict[str, int] = {}
    for item in existing:
        title_key = item.key()
        if title_key:
            title_count[title_key] = title_count.get(title_key, 0) + 1
            by_title.setdefault(title_key, item)
        logo_key = normalize_url(item.logo)
        if logo_key:
            logo_count[logo_key] = logo_count.get(logo_key, 0) + 1
            by_logo.setdefault(logo_key, item)
    for key, count in title_count.items():
        if count > 1:
            by_title.pop(key, None)
    for key, count in logo_count.items():
        if count > 1:
            by_logo.pop(key, None)
    return by_title, by_logo


# ---------------------------------------------------------------------------
# Conferência das bases de API nos arquivos do site (diagnóstico)
# ---------------------------------------------------------------------------

# Rotas que o bundle do site define para a API de transmissões: a primeira é
# montada como ``{apiUrl}/streamingview/api/v1`` e a segunda alimenta o page
# builder (``{apiUrl}/mediaview/api/v1`` + ``/pagebuilder/menu`` e
# ``/pagebuilder/pages/<id>/rows``). O terceiro marcador confirma a base
# *mediaview* em si: sem ele, uma troca de base do page builder passaria
# despercebida — ``pagebuilder`` continuaria presente no caminho da rota.
SITE_API_MARKERS = ("streamingview/api/v1", "mediaview/api/v1", "pagebuilder")


def confirm_site_api(timeout: float) -> None:
    """Confirma, nos arquivos do site, as bases de API usadas pela descoberta.

    A página inicial publica ``window.__APP_CONFIG__`` com o ``apiUrl`` que o
    bundle usa para montar ``{apiUrl}/streamingview/api/v1``; o bundle
    principal e os chunks por ele referenciados (code splitting do Angular)
    contêm as rotas ``streamingview/api/v1`` e ``pagebuilder``. Ler esses
    arquivos mostra que os endpoints consultados pelo script continuam sendo
    os que o próprio site usa.

    É apenas diagnóstico: qualquer falha vira aviso e a atualização segue
    normalmente — nenhuma regra permite interromper por indisponibilidade
    momentânea.
    """
    try:
        home = http_get(f"{SITE_URL}/", timeout=timeout, retries=1)
        if home.status != 200:
            raise FetchError(f"HTTP {home.status}")
        html = decode_body(home.body)
    except Exception as exc:  # noqa: BLE001 - diagnóstico nunca interrompe
        log(f"AVISO: não foi possível ler a página inicial do site: {exc}")
        return

    api_url = ""
    match = re.search(r'"apiUrl"\s*:\s*"([^"]+)"', html)
    if match:
        api_url = match.group(1).strip().rstrip("/")
    if api_url and api_url != API_BASE:
        log(
            f"AVISO: o site passou a usar outra base de API ({api_url}) e o "
            f"script continua consultando {API_BASE}."
        )
        return

    match = re.search(r'<script[^>]+src="([^"]+\.js[^"]*)"', html)
    if not match:
        log("AVISO: bundle principal do site não encontrado no HTML.")
        return
    bundle_url = urllib.parse.urljoin(f"{SITE_URL}/", match.group(1))

    def scan(text: str, found: set[str]) -> None:
        for marker in SITE_API_MARKERS:
            if marker in text:
                found.add(marker)

    found: set[str] = set()
    scanned = 0
    try:
        asset = http_get(bundle_url, timeout=timeout, retries=1)
    except Exception as exc:  # noqa: BLE001
        log(f"AVISO: não foi possível ler o bundle do site: {exc}")
        return
    if asset.status != 200:
        log(f"AVISO: bundle do site respondeu HTTP {asset.status}.")
        return
    scanned = 1
    bundle_text = decode_body(asset.body)
    scan(bundle_text, found)

    # Chunks referenciados pelo bundle, na ordem em que aparecem.
    queue: list[str] = []
    seen_assets = {bundle_url}
    for name in re.findall(r'"((?:\./)?chunk-[A-Za-z0-9]+\.js)"', bundle_text):
        target = urllib.parse.urljoin(bundle_url, name)
        if target not in seen_assets:
            seen_assets.add(target)
            queue.append(target)

    while (
        queue
        and scanned < SITE_BUNDLE_SCAN_LIMIT
        and not all(marker in found for marker in SITE_API_MARKERS)
    ):
        url = queue.pop(0)
        scanned += 1
        try:
            asset = http_get(url, timeout=timeout, retries=1)
        except Exception:  # noqa: BLE001 - chunk indisponível não é erro
            continue
        if asset.status == 200:
            scan(decode_body(asset.body), found)

    missing = [marker for marker in SITE_API_MARKERS if marker not in found]
    if missing:
        log(
            "AVISO: rota(s) "
            + ", ".join(missing)
            + f" não localizada(s) nos {scanned} arquivo(s) JS lidos do site; "
            "a descoberta continua pelos endpoints oficiais da API."
        )
    else:
        log(
            f"Site conferido: apiUrl={api_url or API_BASE}; rotas "
            f"{', '.join(SITE_API_MARKERS)} localizadas no bundle "
            f"({scanned} arquivo(s) JS lido(s))."
        )


# Rotas conhecidas da página "Ao Vivo" no site. A primeira é o endereço
# documentado do projeto; a segunda é a rota que o bundle Angular define
# hoje (``path:"live"``, componente Live) e a terceira é a mesma rota sem
# o prefixo de idioma. O site troca de rota — o endereço documentado já
# respondeu HTTP 404 enquanto ``/pt/live`` respondia 200 — e este check
# deixa a mudança visível no log das execuções do GitHub Actions.
SITE_LIVE_ROUTES = ("/pt/br-ao-vivo", "/pt/live", "/live")


def check_live_routes(timeout: float) -> None:
    """Registra qual rota do site responde para a página "Ao Vivo".

    Diagnóstico puro, como ``confirm_site_api``: nenhuma falha interrompe a
    atualização e a descoberta de canais não depende destas páginas HTML (as
    fileiras vêm do page builder). O objetivo é avisar, em cada execução, se
    o endereço da página mudou de novo.
    """
    statuses: dict[str, str] = {}
    working: list[str] = []
    for route in SITE_LIVE_ROUTES:
        try:
            response = http_get(f"{SITE_URL}{route}", timeout=timeout, retries=1)
            statuses[route] = f"HTTP {response.status}"
            if response.status == 200:
                working.append(route)
        except Exception as exc:  # noqa: BLE001 - diagnóstico nunca interrompe
            statuses[route] = f"falha ({type(exc).__name__})"

    documented = SITE_LIVE_ROUTES[0]
    if working and documented not in working:
        log(
            "AVISO: a página Ao Vivo do site mudou de rota "
            f"({documented} responde {statuses[documented]}); rota atual: "
            f"{', '.join(working)}. As fileiras continuam vindo do page builder."
        )
    elif working:
        log(f"Página Ao Vivo do site respondendo em: {', '.join(working)}.")
    else:
        log(
            "AVISO: nenhuma rota da página Ao Vivo respondeu no site ("
            + "; ".join(f"{route}={status}" for route, status in statuses.items())
            + "); a descoberta segue pelos endpoints oficiais da API."
        )


def discover_channels(
    timeout: float,
    existing: list[Channel] | None = None,
) -> tuple[list[Channel], bool, list[tuple[str, str]]]:
    """Reúne canais contínuos e programas agendados das fontes oficiais.

    A página "Ao Vivo" (page builder) dá a ordem exibida no site; as listas
    da API completam a descoberta caso a página falhe. Nenhum endereço é
    inventado: tudo vem da API da Univervideo.

    O segundo valor indica descoberta completa (page builder + as três listas
    da API responderam). Só com descoberta completa o chamador pode remover
    entradas antigas que não pertençam mais à grade oficial.

    O terceiro valor lista os slugs oficiais que *não* puderam virar canal —
    nenhuma fonte publicou endereço HLS para eles agora e não há endereço
    anterior registrado na playlist (ex.: programa recém-criado cujo fluxo
    ainda não foi publicado). Sem esta lista a perda seria silenciosa: a
    cobertura da grade oficial compara apenas endereços e acusaria tudo
    certo. O chamador reporta esses slugs no resumo para que um canal
    oficial ausente fique visível na execução do GitHub Actions.
    """
    existing = list(existing or [])
    previous_by_title, previous_by_logo = build_identity_indexes(existing)
    pagebuilder, _order_by_slug, pagebuilder_ok = fetch_pagebuilder(timeout)
    list_type1_ok = False
    list_all_ok = False
    session_list_ok = False
    pagebuilder_by_slug = {c.slug: c for c in pagebuilder if c.slug}
    cache: dict[str, dict[str, Any] | None] = {}
    info: dict[str, dict[str, str]] = {}
    ordered: list[str] = []
    seen: set[str] = set()
    unresolved: list[tuple[str, str]] = []

    def register(slug: str) -> None:
        if slug and slug not in seen:
            seen.add(slug)
            ordered.append(slug)

    # 1) Canais contínuos (type=1): permanecem no ar 24h.
    try:
        for item in fetch_stream_list(1, timeout):
            remember_list_item(item, info)
            register(clean_text(item.get("slug")))
        list_type1_ok = True
    except FetchError as exc:
        log(f"AVISO: lista de canais contínuos indisponível: {exc}")

    # 2) Programas agendados (sem o parâmetro type a lista traz os agendados).
    try:
        for item in fetch_stream_list(None, timeout):
            remember_list_item(item, info)
            slug = clean_text(item.get("slug"))
            if not slug or slug in seen:
                continue
            if not (
                item.get("is_scheduled") is True or item.get("scheduled") is True
            ):
                continue
            register(slug)
        list_all_ok = True
    except FetchError as exc:
        log(f"AVISO: lista de programas agendados indisponível: {exc}")

    # 2b) As demais consultas que a página "Ao Vivo" do site faz hoje: o
    #     componente Live (rota ``/live`` do bundle Angular) chama
    #     ``listStreams(type=1|2|3)`` além de ``listSessions``. ``type=1``
    #     está no passo 1, ``type=2`` ("upcoming") devolve os mesmos
    #     programas agendados do passo 2 e ``type=3`` ("recently broadcast")
    #     traz transmissões já encerradas — das quais só entra o que o CMS
    #     ainda publica com endereço HLS (continua assistível). Um item sem
    #     endereço nunca entra: é conteúdo encerrado sem fluxo publicado.
    #     A cobertura oficial (page builder + as três listas) não depende
    #     destas consultas: se falharem, nada é removido por causa delas.
    for extra_type in (2, 3):
        try:
            extra_items = fetch_stream_list(extra_type, timeout)
        except FetchError as exc:
            log(f"AVISO: lista de transmissões (type={extra_type}) indisponível: {exc}")
            continue
        for item in extra_items:
            remember_list_item(item, info)
            slug = clean_text(item.get("slug"))
            if not slug or slug in seen:
                continue
            if not clean_text(item.get("hls_url") or item.get("hls_playlist_url")):
                continue
            register(slug)

    # 3) "Outros canais" da página Live (/live): é a única fonte oficial que
    #    relaciona canais como a Unifé TV, ausente de /live/stream/list?type=1.
    #    Itens com publish_status=4 também são registrados: é o caso de
    #    programas como "Palavra Amiga (23h)", que ainda vão ao ar e por isso
    #    não publicam endereço HLS agora (o endereço oficial anterior da
    #    playlist é reaproveitado em build_channel).
    try:
        for item in fetch_live_sessions(timeout):
            remember_list_item(item, info)
            slug = clean_text(item.get("slug"))
            if not slug:
                continue
            register(slug)
        session_list_ok = True
    except FetchError as exc:
        log(f"AVISO: lista de canais da página Live indisponível: {exc}")

    # 4) Itens da página "Ao Vivo" que não apareceram nas listas acima.
    for local in pagebuilder:
        # Só entra o que é transmissão: um item sem endereço HLS e ausente
        # das listas oficiais é conteúdo sob demanda que as páginas
        # regionais listam junto com os ao vivo (ex.: filmes e séries na
        # página europeia). Ele não pode ser tratado como canal — e nem
        # herdar o endereço de um canal pelo título.
        if not (local.url or local.scheduled or local.slug in info):
            continue
        register(local.slug)

    channels: list[Channel] = []
    for position, slug in enumerate(ordered):
        channel = build_channel(
            slug,
            timeout=timeout,
            pagebuilder_by_slug=pagebuilder_by_slug,
            cache=cache,
            info=info,
            fallback_order=10**6 + position,
            previous_by_title=previous_by_title,
            previous_by_logo=previous_by_logo,
        )
        if channel is not None:
            channels.append(channel)
            continue
        # build_channel só devolve None quando nenhuma fonte oficial (e nem
        # a playlist anterior) tem endereço HLS para este slug. O nome vem
        # das mesmas fontes usadas ali — nunca é inventado — e o slug entra
        # no resumo para que um canal oficial ausente fique visível.
        local = pagebuilder_by_slug.get(slug)
        details = cache.get(slug)
        title = clean_text(details.get("title")) if isinstance(details, dict) else ""
        if not title and local is not None:
            title = local.title
        if not title:
            title = clean_text(info.get(slug, {}).get("title"))
        unresolved.append((slug, title or slug))

    # Canais 24h primeiro; depois os programas, na ordem exibida no site.
    channels.sort(
        key=lambda c: (1 if c.scheduled else 0, c.order, c.title.casefold())
    )
    complete = (
        pagebuilder_ok
        and list_type1_ok
        and list_all_ok
        and session_list_ok
        and bool(channels)
    )
    return channels, complete, unresolved


# ---------------------------------------------------------------------------
# Validação HLS
# ---------------------------------------------------------------------------


def extract_variant_urls(manifest: str) -> list[str]:
    variants: list[str] = []
    expect_variant = False
    for raw_line in manifest.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-STREAM-INF"):
            expect_variant = True
            continue
        if expect_variant and not line.startswith("#"):
            variants.append(line)
            expect_variant = False
    return variants


def _is_media_playlist(text: str) -> bool:
    return "#EXTINF" in text or "#EXT-X-TARGETDURATION" in text or "#EXT-X-MEDIA-SEQUENCE" in text


def _has_segments(text: str) -> bool:
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            return True
    return False


def _segment_urls(base_url: str, text: str) -> list[str]:
    """Todas as URLs de segmento da playlist, na ordem em que aparecem."""
    segments: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#"):
            segments.append(urllib.parse.urljoin(base_url, line))
    return segments


# Número máximo de segmentos testados por playlist (do mais recente ao mais
# antigo). Quatro basta para confirmar sinal sem gastar muitas requisições.
MAX_SEGMENT_PROBES = 4


def _check_segments(
    base_url: str, text: str, timeout: float
) -> tuple[bool, str, bool, bool]:
    """Garante que a playlist aponta para um segmento realmente acessível.

    Os segmentos são testados do mais recente para o mais antigo. Em fluxos
    rápidos (ex.: rádio da Rede Aleluia, ~8 s por segmento) o primeiro
    segmento listado já pode ter sido expirado no CDN enquanto o stream segue
    no ar — testar só o primeiro produziria um falso negativo.

    Retorna (ok, detalhe, falha_temporária, fora_do_ar).
    """
    segments = _segment_urls(base_url, text)
    if not segments:
        return False, "sem URL de segmento", False, True

    candidates = list(reversed(segments))[:MAX_SEGMENT_PROBES]

    transient = False
    # Só é "fora do ar" se todos os testes falharem com 404/410.
    offair = True
    last_detail = ""

    for segment in candidates:
        try:
            response = http_get(
                segment,
                timeout=min(timeout, 15.0),
                retries=1,
                headers={"Range": "bytes=0-4095"},
            )
        except FetchError as exc:
            last_detail = f"segmento inacessível: {exc}"
            transient = True
            offair = False
            continue
        if response.status in (200, 206) and response.body:
            return True, f"segmento HTTP {response.status}", False, False
        last_detail = f"segmento HTTP {response.status}"
        if response.status in RETRYABLE_STATUS or response.status >= 500:
            transient = True
            offair = False
        elif response.status not in (404, 410):
            offair = False

    if not last_detail:
        last_detail = "sem URL de segmento"
    return False, last_detail, transient, offair


def typo_url_candidates(url: str) -> list[str]:
    """Endereços corrigidos para um manifesto com erro de digitação.

    O CMS da Univervideo já publicou ".../master.m3u88" (um "8" a mais) para
    o "Morning Show (7h)". Aqui só é gerada a variante com os dígitos
    excedentes removidos de ".../m3u8<8+>"; ela é usada exclusivamente se
    responder como fluxo HLS ao vivo — nunca sem confirmação no servidor.
    """
    try:
        parts = urllib.parse.urlsplit((url or "").strip())
    except ValueError:
        return []
    match = re.match(r"^(.*\.m3u8)(8+)$", parts.path, flags=re.IGNORECASE)
    if not match:
        return []
    fixed = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, match.group(1), parts.query, parts.fragment)
    )
    if normalize_url(fixed) == normalize_url(url):
        return []
    return [fixed]


def master_age_hours(last_modified: str, now: datetime | None = None) -> float | None:
    """Idade em horas do ``Last-Modified`` do manifesto master.

    Devolve ``None`` quando o header está ausente ou ilegível: nesse caso o
    endereço é mantido (nunca se remove algo por falta de prova).
    """
    text = clean_text(last_modified)
    if not text:
        return None
    try:
        moment = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    reference = now or datetime.now(timezone.utc)
    return (reference - moment).total_seconds() / 3600.0


# Idade mínima do manifesto master para tratar um endereço antigo como
# abandonado em vez de indisponibilidade momentânea. Um encoder que parou de
# publicar aquele caminho há dias não é falha temporária — e o endereço só
# sai da playlist se o mesmo canal já estiver presente com o endereço
# oficial atual (mesmo título oficial).
SUPERSEDED_MASTER_MIN_AGE_HOURS = 24 * 7


def validate_live_hls(url: str, timeout: float) -> ValidationResult:
    """Confirma que a URL entrega um fluxo HLS de transmissão ao vivo.

    Um manifesto válido que termina com #EXT-X-ENDLIST é uma playlist fechada
    (gravada/VOD), portanto não é transmissão ao vivo.
    """
    if not url.casefold().startswith(("http://", "https://")):
        return ValidationResult(False, False, "URL não HTTP(S)", definitive=True)

    transient = False

    try:
        response = http_get(url, timeout=timeout, retries=1)
    except FetchError as exc:
        return ValidationResult(False, False, f"erro de rede: {exc}", transient=True)

    if response.status in (404, 410):
        return ValidationResult(
            False,
            False,
            f"HTTP {response.status} (fluxo ainda não publicado)",
            definitive=True,
            offair=True,
        )
    if response.status in UNAVAILABLE_STATUS:
        # O servidor respondeu, mas o conteúdo não está disponível agora
        # (fora do ar, restrição geográfica ou autenticação). Tratado como
        # falha temporária: recebe nova tentativa e nunca serve de base para
        # remover um canal da playlist.
        return ValidationResult(
            False,
            False,
            f"HTTP {response.status} (conteúdo indisponível no momento; "
            "não é link morto)",
            transient=True,
            offair=True,
        )
    if response.status != 200:
        transient = response.status in RETRYABLE_STATUS or response.status >= 500
        return ValidationResult(
            False, False, f"HTTP {response.status}", transient=transient
        )

    # Caminhos relativos do manifesto (variantes/segmentos) são resolvidos
    # contra o endereço final após redirecionamentos (ex.: azion/dacast).
    final_url = response.url or url
    master_last_modified = clean_text(response.headers.get("last-modified", ""))
    text = decode_body(response.body).lstrip("\ufeff \t\r\n")
    if not text.upper().startswith("#EXTM3U"):
        content_type = response.headers.get("content-type", "desconhecido")
        return ValidationResult(
            False,
            False,
            f"conteúdo não é HLS (content-type: {content_type})",
            definitive=True,
        )

    variants = extract_variant_urls(text)
    if variants:
        # O master sozinho não basta: é preciso confirmar a playlist de mídia.
        problems: list[str] = []
        variant_transient = False
        variant_offair = False
        for variant in variants[:3]:
            variant_url = urllib.parse.urljoin(final_url, variant.strip())
            try:
                variant_response = http_get(variant_url, timeout=timeout, retries=1)
            except FetchError as exc:
                problems.append(f"variante: {exc}")
                variant_transient = True
                continue
            if variant_response.status != 200:
                problems.append(f"variante HTTP {variant_response.status}")
                if (
                    variant_response.status in RETRYABLE_STATUS
                    or variant_response.status >= 500
                ):
                    variant_transient = True
                if variant_response.status in (404, 410) or (
                    variant_response.status in UNAVAILABLE_STATUS
                ):
                    # Fora do ar agora (o manifesto continua publicado).
                    variant_offair = True
                continue
            variant_text = decode_body(variant_response.body).lstrip("\ufeff \t\r\n")
            if not variant_text.upper().startswith("#EXTM3U"):
                problems.append("variante sem manifesto HLS")
                continue
            if not _is_media_playlist(variant_text):
                problems.append("variante não é playlist de mídia")
                continue
            if not _has_segments(variant_text):
                problems.append("variante sem segmentos")
                variant_offair = True
                continue
            if "#EXT-X-ENDLIST" in variant_text:
                return ValidationResult(
                    False,
                    False,
                    f"playlist fechada (gravada), não é transmissão ao vivo: {variant_url}",
                    url_checked=variant_url,
                    playable=True,
                )
            (
                segment_ok,
                segment_detail,
                segment_transient,
                segment_offair,
            ) = _check_segments(
                variant_response.url or variant_url, variant_text, timeout
            )
            if not segment_ok:
                problems.append(segment_detail)
                variant_transient = variant_transient or segment_transient
                variant_offair = variant_offair or segment_offair
                continue
            return ValidationResult(
                True,
                True,
                f"master + playlist de mídia ao vivo ({variant_url}); {segment_detail}",
                url_checked=variant_url,
                playable=True,
            )
        return ValidationResult(
            False,
            False,
            "master HLS sem playlist de mídia utilizável: " + "; ".join(problems),
            url_checked=url,
            transient=variant_transient,
            offair=variant_offair and not variant_transient,
            master_ok=True,
            last_modified=master_last_modified,
        )

    if not _is_media_playlist(text):
        return ValidationResult(
            False,
            False,
            "manifesto HLS sem playlist de mídia",
            offair=True,
            master_ok=True,
            last_modified=master_last_modified,
        )
    if not _has_segments(text):
        return ValidationResult(
            False,
            False,
            "playlist de mídia sem segmentos",
            offair=True,
            master_ok=True,
            last_modified=master_last_modified,
        )
    if "#EXT-X-ENDLIST" in text:
        return ValidationResult(
            False,
            False,
            "playlist fechada (gravada), não é transmissão ao vivo",
            url_checked=url,
            playable=True,
            master_ok=True,
        )
    (
        segment_ok,
        segment_detail,
        segment_transient,
        segment_offair,
    ) = _check_segments(final_url, text, timeout)
    if not segment_ok:
        return ValidationResult(
            False,
            False,
            f"playlist ao vivo sem segmento acessível: {segment_detail}",
            url_checked=url,
            transient=segment_transient,
            offair=segment_offair,
            master_ok=True,
            last_modified=master_last_modified,
        )
    return ValidationResult(
        True,
        True,
        f"playlist de mídia ao vivo; {segment_detail}",
        url_checked=url,
        playable=True,
        master_ok=True,
        last_modified=master_last_modified,
    )


# ---------------------------------------------------------------------------
# Playlist existente
# ---------------------------------------------------------------------------


def read_existing_playlist(path: Path) -> list[Channel]:
    if not path.exists():
        return []

    try:
        raw = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        log(f"AVISO: não foi possível ler {path}: {exc}")
        return []

    channels: list[Channel] = []
    pending_title = ""
    pending_attrs: dict[str, str] = {}

    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTM3U"):
            continue
        if line.startswith("#EXTINF:"):
            pending_attrs, pending_title = parse_extinf(line[len("#EXTINF:"):])
            continue
        if line.startswith("#"):
            continue
        if line.casefold().startswith(("http://", "https://")):
            title = pending_title.strip() or urllib.parse.urlsplit(line).path.rsplit("/", 1)[-1]
            channels.append(
                Channel(
                    title=title,
                    url=line,
                    source="preserved",
                    order=10**9 + len(channels),
                    validation_detail="entrada existente",
                    attrs=dict(pending_attrs),
                )
            )
            pending_title = ""
            pending_attrs = {}
            continue
        # Linha desconhecida: ignora, mas não interrompe a leitura.
        if pending_title:
            pending_title = ""
            pending_attrs = {}

    return channels


# ---------------------------------------------------------------------------
# Mesclagem
# ---------------------------------------------------------------------------


def build_previous_indexes(
    existing: list[Channel],
) -> tuple[dict[str, Channel], dict[str, list[Channel]]]:
    """Indexa a playlist atual por URL normalizada e por nome normalizado.

    O índice por nome guarda uma *lista*: a Univervideo usa o mesmo título
    oficial em streams diferentes (ex.: "Terapia do Amor (20h)" em pt, México
    e EUA), então um único registro por nome apontaria para o canal errado.
    """
    by_url: dict[str, Channel] = {}
    by_name: dict[str, list[Channel]] = {}
    for item in existing:
        url_key = normalize_url(item.url)
        if url_key:
            by_url.setdefault(url_key, item)
        by_name.setdefault(item.key(), []).append(item)
    return by_url, by_name


def find_previous(
    channel: Channel,
    by_url: dict[str, Channel],
    by_name: dict[str, list[Channel]],
) -> Channel | None:
    """Encontra o registro anterior do mesmo canal, sem ambiguidade.

    Ordem de correspondência:
      1. URL exata (canal cujo endereço não mudou);
      2. nome, quando existe apenas um canal com esse nome;
      3. nome + mesmo logo, quando o título se repete em streams distintos.

    Se o nome for ambíguo e não houver como desambiguar, devolve None: é
    melhor não herdar URL/logo de outro canal do que associar o dado errado.
    """
    previous = by_url.get(normalize_url(channel.url))
    if previous is not None:
        return previous

    candidates = by_name.get(channel.key(), [])
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    logo = normalize_url(channel.logo)
    if logo:
        same_logo = [
            item for item in candidates if normalize_url(item.logo) == logo
        ]
        if len(same_logo) == 1:
            return same_logo[0]
    return None


def merge_channels(
    fresh: list[Channel],
    existing: list[Channel],
) -> list[Channel]:
    """Junta o resultado desta execução com a playlist atual, sem duplicar.

    Regras:
      * uma entrada por URL normalizada;
      * mesmo slug => mesmo canal; slugs oficiais diferentes => canais
        diferentes, mesmo quando o título e o host coincidem (ex.: os três
        "Encontro com Deus (9h30)" — inglês, espanhol e português — usam o
        mesmo host ``index.akamaized.net`` e o mesmo título, mas são fluxos
        distintos publicados pelo site);
      * mesmo título e mesmo host => mesmo canal quando falta o slug (é o
        caso das entradas já gravadas na playlist cujo endereço mudou com a
        data, ex.: ``.../programas1712`` e ``.../programas1812``);
      * mesmo título em hosts diferentes => canais distintos usados pelo
        próprio site (ex.: "Terapia do Amor (20h)" transmitida em português,
        México e EUA) e todos são preservados.
      * quando a playlist atual guarda *vários* endereços oficiais com o
        mesmo título no mesmo host (os três "Encontro com Deus (9h30)"),
        nenhum deles é absorvido por outro endereço: cada entrada antiga
        continua com o seu fluxo. Sem essa regra, uma execução em que a API
        só devolve um dos slugs apagaria os demais canais da playlist.
    """
    existing_by_url, existing_by_name = build_previous_indexes(existing)

    # Quantos endereços distintos a playlist atual tem por (título, host).
    # Um grupo com várias entradas é um conjunto de fluxos oficiais
    # diferentes com o mesmo nome e jamais pode ser fundido.
    group_size: dict[tuple[str, str], int] = {}
    for item in existing:
        if not item.key():
            continue
        group_key = (item.key(), url_host(item.url))
        group_size[group_key] = group_size.get(group_key, 0) + 1

    merged: list[Channel] = []

    def same_host(left: str, right: str) -> bool:
        host = url_host(left)
        return bool(host) and host == url_host(right)

    def slug_base(value: str) -> str:
        """Slug sem o sufixo numérico de republicação do CMS.

        O site republica o mesmo canal com um "-N" quando o programa muda
        (ex.: ``morning-show-7-am`` -> ``morning-show-7-am-1``); sem isso as
        duas publicações do mesmo programa virariam duas entradas iguais na
        playlist.
        """
        return re.sub(r"-\d+$", "", value or "")

    def same_channel(left: Channel, right: Channel) -> bool:
        if normalize_url(left.url) == normalize_url(right.url):
            return True
        # Slugs oficiais distintos identificam canais distintos. Isso importa
        # quando o site publica fluxos diferentes com o mesmo título no mesmo
        # host (ex.: "Encontro com Deus (9h30)" em inglês e em espanhol, ambos
        # em index.akamaized.net). Entradas antigas não têm slug e continuam
        # sendo comparadas por título + host, preservando a regra que une o
        # mesmo programa quando o endereço muda com a data.
        if left.slug and right.slug:
            if left.slug == right.slug:
                return True
            # Mesmo canal republicado com sufixo numérico: só une quando a
            # base do slug e o host coincidem. Também exige o mesmo título
            # oficial e o mesmo logotipo (ou ausente) — ou, havendo logotipos
            # diferentes, o mesmo fluxo com os dígitos (data) trocados. Sem
            # isso, versões em idiomas diferentes do mesmo programa — que o
            # CMS publica com títulos iguais e slugs que diferem apenas pelo
            # sufixo, como ``study-of-the-word-of-god-8-pm`` (pt) e
            # ``study-of-the-word-of-god-8-pm-1`` (es) — seriam fundidas numa
            # única entrada e um canal oficial ficaria fora da playlist.
            if slug_base(left.slug) != slug_base(right.slug):
                return False
            if not same_host(left.url, right.url) or left.key() != right.key():
                return False
            left_logo = normalize_url(left.logo)
            right_logo = normalize_url(right.logo)
            if not (left_logo and right_logo and left_logo != right_logo):
                return True
            # Logos diferentes: em geral são versões em outro idioma do mesmo
            # programa (ex.: "Estudo da Palavra de Deus (20h)" em português
            # ``templo2312`` e em espanhol ``tsespanho2312``), que precisam
            # continuar em entradas separadas. Mas o CMS também gera um
            # logotipo novo a cada republicação do mesmo programa para outro
            # dia (``speak-im-listening-1245-am`` -> ``...-1``,
            # ``programas2312`` -> ``programas2412``): nesse caso os caminhos
            # dos fluxos são o mesmo com os dígitos (data) trocados e as duas
            # publicações seguem como uma única entrada.
            return same_dated_stream(left.url, right.url)
        if left.key() != right.key():
            return False
        if same_host(left.url, right.url):
            return True
        # Endereço oficial atual do mesmo canal migrado para outro host/CDN:
        # a entrada antiga (preservada, sem slug) e a nova (oficial, com
        # slug) têm o mesmo título e o mesmo caminho de fluxo, mudando apenas
        # o host e o número do live. É o mesmo canal, não dois fluxos.
        if (left.source == "preserved") != (right.source == "preserved"):
            left_path = stream_path_signature(left.url)
            right_path = stream_path_signature(right.url)
            if left_path and left_path == right_path:
                return True
        return False

    def on_page(channel: Channel) -> bool:
        """Está na página "Ao Vivo" atual do site?"""
        return bool(channel.extra.get("on_page"))

    def should_replace(current: Channel, candidate: Channel) -> bool:
        """Decide qual entrada de um mesmo canal permanece na playlist."""
        if candidate.source == "preserved":
            # Entrada antiga nunca sobrescreve o endereço oficial atual.
            return False
        if current.source == "preserved":
            return True
        # Dois endereços oficiais do mesmo canal: fica o que estiver no ar.
        if candidate.verified and candidate.live and not (
            current.verified and current.live
        ):
            return True
        if current.verified and current.live and not (
            candidate.verified and candidate.live
        ):
            return False
        # Nenhum dos dois no ar agora (programa fora do horário): fica o
        # endereço que a página "Ao Vivo" do site publica hoje — é ele que o
        # próprio site oferece ao usuário e que passará a valer na exibição.
        if on_page(candidate) and not on_page(current):
            return True
        if on_page(current) and not on_page(candidate):
            return False
        return False

    def schedule_rank(channel: Channel) -> tuple[float, int]:
        """Ordem de preferência entre dois programas do mesmo fluxo.

        Fica o programa mais próximo do momento atual (o que está no ar ou o
        próximo a entrar); horário desconhecido perde para qualquer horário
        conhecido e, em empate, o futuro vence o já exibido.
        """
        moment = parse_schedule(channel.schedule_at)
        if moment is None:
            return (float("inf"), 1)
        delta = (moment - datetime.now(timezone.utc)).total_seconds()
        return (abs(delta), 0 if delta >= 0 else 1)

    def protected(channel: Channel) -> bool:
        """A playlist atual tem vários endereços oficiais com esse título+host?"""
        if not channel.key():
            return False
        return group_size.get((channel.key(), url_host(channel.url)), 0) > 1

    def keep_distinct(left: Channel, right: Channel) -> bool:
        """Dois registros que não podem ser fundidos em um só.

        Só entra em conflito quem é uma entrada antiga de um grupo com
        vários endereços oficiais: ela representa um fluxo próprio e não
        pode ser substituída — nem absorver — outro endereço. Entradas com
        a mesma URL continuam unidas (é o mesmo fluxo), e também as que são
        o mesmo programa republicado com a data trocada no caminho do fluxo
        (``.../programas2312`` -> ``.../programas2412``): nesse caso a
        entrada antiga é absorvida pela atual, que é o endereço publicado
        hoje na página "Ao Vivo" — sem isso a playlist acumularia uma
        entrada para cada dia do mesmo programa.
        """
        if normalize_url(left.url) == normalize_url(right.url):
            return False
        if same_dated_stream(left.url, right.url):
            return False
        if left.source == "preserved" and protected(left):
            return True
        if right.source == "preserved" and protected(right):
            return True
        return False

    def add(channel: Channel) -> bool:
        if not normalize_url(channel.url) or not channel.key():
            return False
        for index, other in enumerate(merged):
            if not same_channel(channel, other):
                continue
            if keep_distinct(channel, other):
                continue
            replace = should_replace(other, channel)
            if (
                not replace
                and other.source != "preserved"
                and channel.source != "preserved"
                and other.scheduled
                and channel.scheduled
                and channel.key() != other.key()
                and schedule_rank(channel) < schedule_rank(other)
            ):
                # Dois programas oficiais diferentes publicados no mesmo
                # fluxo (ex.: "Fala Que Eu Te Escuto (0h45)" e "Ensino da fé
                # (9h30)", ambos em .../programas1912/master.m3u8): uma única
                # entrada por URL, com o nome do programa em
                # exibição/próxima exibição. Quando o título é o mesmo
                # (republicação do mesmo programa no dia seguinte, ex.:
                # "Palavra Amiga (23h)" -> .../programas22123), prevalece o
                # endereço oficial da página "Ao Vivo" atual; não pode uma
                # gravação de ontem substituir o fluxo de hoje por estar
                # cronologicamente mais perto do momento atual.
                replace = True
                log(
                    f"  [PROGRAMA] {channel.title} substitui {other.title} "
                    "no mesmo fluxo oficial."
                )
            if replace:
                for name, value in other.attrs.items():
                    if not clean_text(channel.attrs.get(name)):
                        channel.attrs[name] = value
                channel.aliases.update(other.aliases)
                if other.url and normalize_url(other.url) != normalize_url(channel.url):
                    channel.aliases.add(normalize_url(other.url))
                merged[index] = channel
            elif normalize_url(channel.url) != normalize_url(other.url):
                other.aliases.add(normalize_url(channel.url))
            return False
        merged.append(channel)
        return True

    # 1) Canais confirmados nesta execução.
    for channel in fresh:
        # Preserva metadados já existentes (tvg-id, tvg-logo, group-title...)
        # quando a API não os fornece novamente.
        previous = find_previous(channel, existing_by_url, existing_by_name)
        if previous is not None:
            for name, value in previous.attrs.items():
                if not clean_text(channel.attrs.get(name)):
                    channel.attrs[name] = value
        add(channel)

    # 2) Canais antigos que não foram confirmados agora. Nunca são removidos
    #    por falha temporária de conexão ou da API (regra obrigatória).
    for channel in existing:
        add(channel)

    # Canais 24h primeiro, depois os programas na ordem do site e, por fim,
    # entradas antigas que não apareceram nesta descoberta.
    merged.sort(
        key=lambda item: (
            1 if (item.scheduled or item.source == "preserved") else 0,
            item.order,
            item.title.casefold(),
        )
    )
    return merged


# ---------------------------------------------------------------------------
# Gravação
# ---------------------------------------------------------------------------


def render_playlist(channels: Iterable[Channel]) -> str:
    lines = ["#EXTM3U"]
    for channel in channels:
        title = clean_text(channel.title) or channel.slug or "Canal"
        # Evita vírgulas/quebras que quebrem o formato EXTINF.
        title = title.replace("\r", " ").replace("\n", " ").replace(",", " -")
        lines.append(format_extinf(channel, title))
        lines.append(channel.url.strip())
    return "\n".join(lines) + "\n"


def validate_playlist_text(content: str) -> list[str]:
    """Checagem estrutural da playlist antes de gravar.

    Devolve a lista de problemas encontrados. Se houver qualquer erro, o
    arquivo atual é mantido intacto (nunca se grava uma playlist quebrada).
    """
    errors: list[str] = []
    lines = [line.strip() for line in content.splitlines() if line.strip()]

    if not lines or lines[0] != "#EXTM3U":
        return ["cabeçalho #EXTM3U ausente ou na posição errada"]

    pending = False
    urls: list[str] = []
    for line in lines[1:]:
        if line.startswith("#EXTINF:"):
            if pending:
                errors.append("#EXTINF sem URL correspondente")
                pending = False
            _attrs, title = parse_extinf(line[len("#EXTINF:"):])
            if not title:
                errors.append(f"#EXTINF sem título: {line}")
            pending = True
        elif line.startswith("#"):
            continue
        elif line.startswith(("http://", "https://")):
            if not pending:
                errors.append(f"URL sem #EXTINF: {line}")
            pending = False
            urls.append(line)
        else:
            errors.append(f"linha inválida: {line}")

    if pending:
        errors.append("último #EXTINF sem URL")

    if not urls:
        errors.append("playlist sem nenhuma URL")

    # Duplicatas são comparadas também na forma normalizada (esquema e host em
    # minúsculas): dois endereços que só diferem em caixa são o mesmo fluxo e
    # não podem chegar ao arquivo. Uma entrada repetida literal continua sendo
    # pega pelo mesmo critério.
    normalized_seen: dict[str, str] = {}
    repeated: set[str] = set()
    for url in urls:
        key = normalize_url(url)
        if key in normalized_seen:
            repeated.add(url)
        else:
            normalized_seen[key] = url
    for url in sorted(repeated):
        errors.append(f"URL duplicada: {url}")

    return errors


def write_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Atualiza a playlist Univervideo.m3u com os canais ao vivo."
    )
    parser.add_argument(
        "--playlist",
        type=Path,
        default=DEFAULT_PLAYLIST,
        help="Caminho da playlist (padrão: Univervideo.m3u na raiz do projeto).",
    )
    parser.add_argument("--timeout", type=float, default=20.0, help="Timeout HTTP em segundos.")
    parser.add_argument(
        "--no-validate",
        action="store_true",
        help="Não testa os manifestos HLS (não recomendado).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Mostra o resultado sem gravar a playlist.",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help=(
            "Apenas testa os links e logos da playlist atual "
            "(não consulta a API nem grava nada)."
        ),
    )
    parser.add_argument("--verbose", action="store_true", help="Exibe detalhes de cada canal.")
    return parser


def run(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    playlist_path: Path = args.playlist.resolve()

    log("=" * 60)
    log("Univervideo — atualização da playlist")
    log(f"Playlist: {playlist_path}")
    log("=" * 60)

    existing = read_existing_playlist(playlist_path)
    log(f"Entradas existentes: {len(existing)}")

    # ------------------------------------------------------------------
    # Validação HLS
    # ------------------------------------------------------------------
    checked_urls: set[str] = set()
    validated: list[Channel] = []

    def check(channel: Channel, url: str | None = None) -> ValidationResult:
        target = url or channel.url
        result = validate_live_hls(target, timeout=args.timeout)
        checked_urls.add(normalize_url(target))
        if url is None:
            # Endereço oficial com erro de digitação no CMS (ex.:
            # ".../master.m3u88" em vez de ".../master.m3u8"). Só é trocado
            # quando o endereço publicado não responde e a variante
            # corrigida entrega um fluxo HLS ao vivo — nada é assumido.
            if not result.ok and not result.transient and not result.playable:
                for candidate in typo_url_candidates(target):
                    alt = validate_live_hls(candidate, timeout=args.timeout)
                    checked_urls.add(normalize_url(candidate))
                    if alt.ok and alt.live:
                        log(
                            f"  [CORRIGIDO] {channel.title}: {target} não "
                            f"responde; usando {candidate} (HLS ao vivo)."
                        )
                        target = candidate
                        channel.url = candidate
                        result = alt
                        break
            channel.verified = result.ok
            channel.live = result.live
            channel.validation_detail = result.detail
            channel.validation_transient = result.transient
            channel.validation_offair = result.offair
            channel.validation_playable = result.playable
        if args.verbose or args.verify_only or not result.ok:
            if result.ok and result.live:
                status = "OK"
            elif result.playable:
                # Entrega segmentos, mas é uma gravação (programa encerrado).
                status = "GRAVADO"
            elif result.offair and not result.transient:
                status = "FORA DO AR"
            else:
                status = "FALHA"
            log(f"  [{status}] {channel.title}: {target} — {result.detail}")
        return result

    # ------------------------------------------------------------------
    # Modo verificação: só testa a playlist atual, nada é gravado e nenhuma
    # descoberta é feita na API (só HLS e logos).
    # ------------------------------------------------------------------
    if args.verify_only:
        if not existing:
            log("ERRO: playlist vazia ou ausente; nada para verificar.")
            return 1
        live_ok = 0
        recorded = 0
        offair = 0
        transient_failures = 0
        logo_ok = 0
        logo_pending = 0
        seen_urls: set[str] = set()
        duplicates = 0
        for channel in existing:
            url_key = normalize_url(channel.url)
            if url_key in seen_urls:
                duplicates += 1
                log(f"  [DUPLICADO] {channel.title}: {channel.url}")
            seen_urls.add(url_key)

            result = check(channel)
            if result.ok and result.live:
                live_ok += 1
            elif result.transient:
                transient_failures += 1
            elif result.playable:
                # Ainda entrega segmentos (programa já encerrado/gravado):
                # o link funciona, apenas não é transmissão ao vivo agora.
                recorded += 1
            else:
                offair += 1

            logo = channel.logo
            if logo:
                ok, _transient = validate_image(logo, timeout=args.timeout)
                if ok:
                    logo_ok += 1
                else:
                    logo_pending += 1
                    log(f"  [LOGO] {channel.title}: logo sem confirmar ({logo})")

        log("-" * 60)
        log(f"Canais na playlist: {len(existing)}")
        log(f"URLs distintos: {len(seen_urls)} (duplicados: {duplicates})")
        log(f"Links HLS ao vivo: {live_ok}")
        log(f"Links reproduzíveis (gravação encerrada): {recorded}")
        log(f"Fluxos fora do ar agora: {offair}")
        log(f"Falhas temporárias: {transient_failures}")
        log(f"Logos válidos: {logo_ok} (sem confirmar: {logo_pending})")
        log("Modo verificação: nenhuma alteração gravada.")
        log("-" * 60)
        return 0 if (live_ok or recorded) else 1

    # ------------------------------------------------------------------
    # Descoberta
    # ------------------------------------------------------------------
    # Conferência dos arquivos do site (bundle + config): diagnóstico
    # opcional, sempre antes da consulta à API e nunca fatal.
    try:
        confirm_site_api(args.timeout)
    except Exception as exc:  # noqa: BLE001 - diagnóstico é opcional
        log(f"AVISO: conferência do site falhou: {type(exc).__name__}: {exc}")

    try:
        check_live_routes(args.timeout)
    except Exception as exc:  # noqa: BLE001 - diagnóstico é opcional
        log(f"AVISO: conferência das rotas do site falhou: {type(exc).__name__}: {exc}")

    discovered: list[Channel] = []
    discovered_unresolved: list[tuple[str, str]] = []
    discovery_ok = True
    discovery_complete = False
    try:
        discovered, discovery_complete, discovered_unresolved = discover_channels(
            timeout=args.timeout, existing=existing
        )
    except FetchError as exc:
        discovery_ok = False
        discovery_complete = False
        log(f"AVISO: API indisponível: {exc}")
        log("A playlist existente será mantida sem alterações.")
    except Exception as exc:  # noqa: BLE001 - segurança: nunca perder a playlist
        discovery_ok = False
        discovery_complete = False
        log(f"AVISO: erro inesperado ao descobrir canais: {type(exc).__name__}: {exc}")
        log("A playlist existente será mantida sem alterações.")

    existing_by_url, existing_by_name = build_previous_indexes(existing)

    if not args.no_validate:

        def adopt_previous(channel: Channel) -> bool:
            """Reutiliza o link antigo do canal quando ele ainda está no ar."""
            previous = find_previous(channel, existing_by_url, existing_by_name)
            if previous is None or normalize_url(previous.url) == normalize_url(channel.url):
                return False
            old_result = check(channel, previous.url)
            if old_result.ok and old_result.live:
                channel.url = previous.url
                channel.verified = True
                channel.live = True
                channel.validation_detail = f"link anterior preservado; {old_result.detail}"
                log(f"  [MANTER] {channel.title}: usando o link anterior.")
                return True
            channel.validation_transient = channel.validation_transient or old_result.transient
            return False

        # 1ª passagem: valida cada canal descoberto.
        pending: list[tuple[Channel, ValidationResult]] = []
        for channel in discovered:
            result = check(channel)
            if result.ok and result.live:
                validated.append(channel)
                continue
            channel.validation_transient = result.transient
            if adopt_previous(channel):
                validated.append(channel)
                continue
            # Programa agendado fora do horário: o endereço vem da página
            # oficial do site e passa a funcionar na hora da exibição. Ele
            # entra na playlist (não é link inventado nem falha da API).
            if channel.scheduled and result.offair and not result.transient:
                channel.validation_detail = f"fora do ar agora; {result.detail}"
                validated.append(channel)
                log(
                    f"  [AGENDADO] {channel.title}: fora do ar agora; "
                    "URL oficial do site mantida."
                )
                continue
            pending.append((channel, result))

        # 2ª passagem: falhas aparentemente transitórias (rede, 5xx, 429...)
        # ganham nova chance antes de ficarem fora da playlist nesta execução.
        retryable = [item for item in pending if item[0].validation_transient]
        if retryable:
            log(f"Nova tentativa para {len(retryable)} canal(is) com falha temporária...")
            time.sleep(3.0)

        still_pending: list[tuple[Channel, ValidationResult]] = []
        for channel, result in pending:
            if channel.validation_transient:
                retry = check(channel)
                if retry.ok and retry.live:
                    validated.append(channel)
                    log(f"  [OK] {channel.title}: recuperado após nova tentativa.")
                    continue
                result = retry
            still_pending.append((channel, result))

        for channel, result in still_pending:
            # Canal da grade oficial: o endereço veio do próprio site, então ele
            # é mantido mesmo sem sinal neste instante (falha temporária do CDN,
            # encoder reiniciando ou programa recém-encerrado). As regras são
            # preservar e nunca descartar por indisponibilidade momentânea.
            channel.validation_detail = f"sem sinal agora; {result.detail}"
            validated.append(channel)
            log(
                f"  [OFICIAL] {channel.title}: sem sinal agora; mantido por "
                "pertencer à grade oficial."
            )
    else:
        validated = list(discovered)

    # ------------------------------------------------------------------
    # Nunca substitui uma playlist não vazia por uma lista vazia
    # ------------------------------------------------------------------
    if not discovery_ok or not validated:
        if existing:
            log("Nenhum canal ao vivo confirmado. Playlist existente preservada.")
            return 0
        log("ERRO: nenhum canal encontrado e a playlist está vazia.")
        return 1

    merged = merge_channels(validated, existing)

    if not merged:
        if existing:
            log("Nenhum canal válido para gravar. Playlist existente preservada.")
            return 0
        log("ERRO: playlist resultante vazia.")
        return 1

    if not args.no_validate:
        for channel in merged:
            if channel.source == "preserved" and channel.validation_detail == "entrada existente":
                check(channel)

    # Entradas antigas que não pertencem mais à grade oficial só são removidas
    # quando a descoberta foi completa (página Ao Vivo + listas da API) e o
    # link não entrega nada reproduzível — confirmado por uma nova verificação
    # depois de uma pausa. Um endereço que ainda toca (mesmo como gravação
    # encerrada), um manifesto HLS que continua publicado (master válido, com
    # as variantes fora do ar por ser fora do horário), uma falha temporária
    # de rede/servidor ou um canal que permanece na grade oficial nunca são
    # removidos.
    if discovery_complete and not args.no_validate:
        candidates = [
            channel
            for channel in merged
            if channel.source == "preserved"
            and not (channel.verified and channel.live)
            and not channel.validation_transient
            and not channel.validation_playable
        ]
        if candidates:
            log(
                f"Confirmando {len(candidates)} entrada(s) fora da grade "
                "oficial antes de considerar remoção..."
            )
            time.sleep(10.0)

        candidate_ids = {id(channel) for channel in candidates}
        kept: list[Channel] = []
        pruned: list[Channel] = []
        for channel in merged:
            if id(channel) not in candidate_ids:
                kept.append(channel)
                continue
            confirm = validate_live_hls(channel.url, timeout=args.timeout)
            checked_urls.add(normalize_url(channel.url))
            # Mantém se ainda há sinal, se a falha é temporária ou se o
            # manifesto continua publicado (master HLS válido). Um fluxo fora
            # do horário responde com o master e as variantes em 404 — é o
            # caso das versões em outro idioma e dos programas agendados — e
            # volta a tocar na hora da exibição; ele não é link morto.
            if confirm.playable or confirm.transient or confirm.master_ok:
                channel.validation_playable = confirm.playable
                channel.validation_transient = confirm.transient
                channel.validation_detail = confirm.detail
                kept.append(channel)
                log(
                    f"  [MANTER] {channel.title}: fluxo continua publicado "
                    f"({confirm.detail}); preservado."
                )
                continue
            channel.validation_detail = confirm.detail
            pruned.append(channel)

        if pruned and kept:
            merged = kept
            for channel in pruned:
                log(
                    f"  [REMOVER] {channel.title}: fora da grade oficial e o "
                    f"link não reproduz nada ({channel.validation_detail})."
                )
        elif pruned:
            log("AVISO: todos os canais seriam removidos; playlist preservada.")

    # ------------------------------------------------------------------
    # Endereço antigo de um canal que hoje publica outro endereço oficial
    # ------------------------------------------------------------------
    # O CMS troca o endereço de um canal ao republicá-lo (o mesmo
    # "Live FJU (16h)" saiu de
    # ``index.akamaized.net/hls/live/2098925/podcast/playlist.m3u8`` e passou
    # a ser publicado em
    # ``bramd.akamaized.net/hls/live/20005656/podcast/playlist.m3u8``). Sem
    # esta etapa o canal aparece duas vezes na playlist, com o mesmo nome.
    #
    # O endereço antigo só é absorvido quando *todas* as condições valem:
    #   * descoberta oficial completa (nada é decidido com a API indisponível);
    #   * ele não é mais publicado por nenhuma fonte oficial da execução;
    #   * existe exatamente uma outra entrada da playlist com o mesmo título
    #     oficial e ela já está com o endereço oficial atual;
    #   * o endereço antigo não reproduz nada agora (não é falha temporária)
    #     e o manifesto continua publicado, mas sem atualização há dias —
    #     o encoder parou de publicar aquele caminho, o que não é uma
    #     indisponibilidade momentânea.
    # O canal nunca sai da playlist: ele continua representado pela entrada
    # com o endereço oficial atual. Nada é inventado.
    if discovery_complete and not args.no_validate and merged:
        official_now = {normalize_url(c.url) for c in discovered if c.url}
        superseded: list[tuple[Channel, Channel, ValidationResult]] = []
        for channel in merged:
            if channel.source != "preserved" or not channel.key():
                continue
            if normalize_url(channel.url) in official_now:
                continue
            others = [
                item
                for item in merged
                if item is not channel and item.key() == channel.key()
            ]
            if len(others) != 1:
                continue
            current = others[0]
            if normalize_url(current.url) not in official_now:
                continue
            confirm = validate_live_hls(channel.url, timeout=args.timeout)
            checked_urls.add(normalize_url(channel.url))
            if confirm.playable or confirm.transient or not confirm.master_ok:
                # Ainda reproduz, falhou por motivo temporário ou o manifesto
                # já foi retirado (caso da poda normal acima).
                continue
            age = master_age_hours(confirm.last_modified)
            if age is None or age < SUPERSEDED_MASTER_MIN_AGE_HOURS:
                # Sem prova de que o endereço está abandonado: mantido.
                continue
            superseded.append((channel, current, confirm))

        if superseded:
            remaining = [
                item
                for item in merged
                if id(item) not in {id(entry) for entry, _current, _confirm in superseded}
            ]
            if remaining:
                merged = remaining
                for channel, current, confirm in superseded:
                    since = confirm.last_modified or "data desconhecida"
                    log(
                        f"  [SUBSTITUIDO] {channel.title}: {channel.url} não é "
                        "mais publicado pela Univervideo e o manifesto está "
                        f"parado desde {since}; o canal continua na playlist "
                        f"com o endereço oficial atual ({current.url})."
                    )

    # Canais da playlist anterior que continuam presentes na nova.
    merged_names = {channel.key() for channel in merged}
    merged_urls = {normalize_url(channel.url) for channel in merged}
    covered_urls_set = set(merged_urls)
    for channel in merged:
        covered_urls_set.update(channel.aliases)
    preserved = sum(
        1
        for item in existing
        if item.key() in merged_names or normalize_url(item.url) in merged_urls
    )
    preserved_only = sum(
        1 for channel in merged if channel.source == "preserved"
    )

    # Cobertura da grade oficial: todo endereço oficial descoberto nesta
    # execução precisa aparecer na playlist final (a mesclagem só une
    # publicações do mesmo fluxo — uma entrada por URL normalizada). Um
    # endereço ausente aqui indicaria que um canal oficial foi perdido;
    # é apenas um aviso diagnóstico e nunca bloqueia a gravação.
    official_urls = {normalize_url(channel.url) for channel in discovered if channel.url}
    covered_urls = len(official_urls & covered_urls_set)
    uncovered = sorted(
        channel.title
        for channel in discovered
        if channel.url and normalize_url(channel.url) not in covered_urls_set
    )
    if uncovered:
        log(
            f"AVISO: {len(uncovered)} canal(is) oficial(is) sem endereço "
            "na playlist final:"
        )
        for title in uncovered:
            log(f"  - {title}")

    # ------------------------------------------------------------------
    # Validação dos tvg-logo (imagens oficiais do CDN da Univervideo)
    # ------------------------------------------------------------------
    logo_results: dict[str, tuple[bool, bool]] = {}

    def check_logo(url: str) -> tuple[bool, bool]:
        """Retorna (é_imagem, falha_temporária) com cache por URL."""
        key = normalize_url(url)
        if key not in logo_results:
            logo_results[key] = validate_image(url, timeout=args.timeout)
        return logo_results[key]

    for channel in merged:
        logo = channel.logo
        if not logo:
            continue
        ok, transient = check_logo(logo)
        if ok:
            continue

        previous = find_previous(channel, existing_by_url, existing_by_name)
        fallback = previous.logo if previous is not None else ""
        if (
            fallback
            and normalize_url(fallback) != normalize_url(logo)
            and check_logo(fallback)[0]
        ):
            channel.attrs["tvg-logo"] = fallback
            log(f"  [LOGO] {channel.title}: usando o logo anterior.")
            continue

        if transient:
            # Falha de rede/servidor: o logo veio da API oficial, então é
            # mantido em vez de ser removido por um problema momentâneo.
            log(f"  [LOGO] {channel.title}: logo inacessível agora (falha temporária); mantido.")
            continue

        if channel.source == "preserved":
            # Não remove metadados de canais antigos por falha temporária.
            log(f"  [LOGO] {channel.title}: logo inacessível agora; mantido por segurança.")
            continue

        log(f"  [LOGO] {channel.title}: logo inválido; campo removido.")
        channel.attrs.pop("tvg-logo", None)

    # Regra 13: toda entrada deve ter um tvg-logo real. Um canal sem logo é
    # apenas avisado (nunca bloqueia a gravação), para o diagnóstico ficar
    # visível também em execuções futuras do GitHub Actions.
    without_logo = [channel for channel in merged if not channel.logo]
    if without_logo:
        log(f"AVISO: {len(without_logo)} canal(is) sem tvg-logo:")
        for channel in without_logo:
            log(f"  - {channel.title}")

    valid_urls = (
        set()
        if args.no_validate
        else {normalize_url(channel.url) for channel in merged if channel.verified}
    )
    scheduled_offair = (
        []
        if args.no_validate
        else [
            c
            for c in merged
            if not c.verified and c.scheduled and not c.validation_playable
        ]
    )
    recorded = (
        []
        if args.no_validate
        else [c for c in merged if not c.verified and c.validation_playable]
    )
    warnings = (
        []
        if args.no_validate
        else [
            c
            for c in merged
            if not c.verified and not c.scheduled and not c.validation_playable
        ]
    )

    content = render_playlist(merged)

    # Estrutura conferida antes de qualquer gravação: se houver problema,
    # o arquivo atual permanece intacto.
    structural_errors = validate_playlist_text(content)
    if structural_errors:
        log("ERRO: playlist resultante inválida; nada foi gravado.")
        for problem in structural_errors:
            log(f"  - {problem}")
        return 1

    log("-" * 60)
    log(f"Canais descobertos (página Ao Vivo + API): {len(discovered)}")
    log(f"  - canais 24h: {sum(1 for c in discovered if not c.scheduled)}")
    log(f"  - programas agendados: {sum(1 for c in discovered if c.scheduled)}")
    log(f"Canais ao vivo confirmados: {len(valid_urls)}")
    log(f"Programas fora do horário (URL oficial mantida): {len(scheduled_offair)}")
    log(f"Links reproduzíveis, mas já encerrados (gravados): {len(recorded)}")
    log(f"Canais na playlist final: {len(merged)}")
    log(f"Links testados: {len(checked_urls)}")
    log(f"Links HLS válidos: {len(valid_urls)}")
    log(f"Canais preservados da playlist anterior: {preserved}")
    log(f"Entradas antigas sem descoberta nova (mantidas): {preserved_only}")
    log(
        f"Cobertura da grade oficial: {covered_urls}/{len(official_urls)} "
        "endereços oficiais na playlist final"
    )
    # Slugs oficiais que nenhuma fonte conseguiu relacionar a um endereço
    # HLS nesta execução. A cobertura acima compara apenas endereços, então
    # sem este aviso um canal oficial sem fluxo publicado desapareceria em
    # silêncio (caso real: programa recém-criado no CMS e ainda sem
    # transmissão). Quando o mesmo canal já está na playlist pelo título,
    # ele está representado e não é avisado.
    if discovered_unresolved:
        merged_slugs = {channel.slug for channel in merged if channel.slug}
        merged_keys = {channel.key() for channel in merged if channel.key()}
        unresolved_now = [
            (slug, title)
            for slug, title in discovered_unresolved
            if slug not in merged_slugs and normalize_name(title) not in merged_keys
        ]
        if unresolved_now:
            log(
                f"AVISO: {len(unresolved_now)} canal(is) oficial(is) sem "
                "endereço HLS em nenhuma fonte (fluxo ainda não publicado):"
            )
            for slug, title in unresolved_now:
                log(f"  - {title} (slug: {slug})")
    log(f"Logos verificados: {len(logo_results)}")
    log(f"Logos válidos: {sum(1 for ok, _ in logo_results.values() if ok)}")
    log(f"Canais com tvg-logo: {len(merged) - len(without_logo)}/{len(merged)}")
    if scheduled_offair:
        log("Programas agendados, ainda sem sinal:")
        for channel in scheduled_offair:
            when = channel.schedule_at or "horário não informado"
            log(f"  - {channel.title} (exibição: {when})")
    if warnings:
        log(f"AVISOS de validação: {len(warnings)}")
        for channel in warnings:
            log(f"  - {channel.title}: {channel.validation_detail}")
    log("-" * 60)

    if args.dry_run:
        log("DRY-RUN: conteúdo que seria gravado:")
        log(content)
        return 0

    try:
        write_atomic(playlist_path, content)
    except OSError as exc:
        log(f"ERRO: não foi possível gravar {playlist_path}: {exc}")
        return 1

    log(f"Playlist gravada: {playlist_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada com proteção extra.

    Qualquer erro inesperado é reportado sem tocar na playlist: o arquivo
    só é reescrito no fim de uma execução bem-sucedida (escrita atômica),
    então uma exceção nunca pode substituir a playlist por uma lista vazia.
    """
    try:
        return run(argv)
    except KeyboardInterrupt:
        log("Execução interrompida; playlist mantida sem alterações.")
        return 130
    except Exception as exc:  # noqa: BLE001 - última linha de defesa
        log(f"ERRO inesperado: {type(exc).__name__}: {exc}")
        log("A playlist existente foi mantida sem alterações.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
