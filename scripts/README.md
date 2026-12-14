# Scripts — Univervideo

## `update_univervideo.py`

Atualiza `Univervideo.m3u` a partir das fontes oficiais da Univervideo.
Somente biblioteca padrão do Python 3 (roda em qualquer GitHub Actions).

```bash
python3 scripts/update_univervideo.py              # atualiza a playlist
python3 scripts/update_univervideo.py --dry-run    # mostra sem gravar
python3 scripts/update_univervideo.py --verbose    # detalha cada canal
python3 scripts/update_univervideo.py --no-validate  # não testa os HLS
```

### Fontes usadas (todas verificadas)

| Fonte | Endpoint |
| --- | --- |
| Canais 24h | `https://prodapi.univervideo.com/streamingview/api/v1/live/stream/list?page=1&limit=100&type=1` |
| Programas agendados | `https://prodapi.univervideo.com/streamingview/api/v1/live/stream/list?page=1&limit=100` |
| Detalhe do canal | `https://prodapi.univervideo.com/streamingview/api/v1/live/watch-stream/<slug>` |
| Página "Ao Vivo" | `https://prodapi.univervideo.com/mediaview/api/v1/pagebuilder/menu?country=BR&lang=pt` e `.../pagebuilder/pages/<pageId>/rows` |
| Logos (tvg-logo) | `new_thumbnail_images` da API servidos por `https://prod-cdn.univervideo.com/` |

Cabeçalhos usados nas chamadas da API: `x-language-code: pt`,
`x-request-type: web`, `Referer`/`Origin: https://www.univervideo.com/`.

Os endpoints acima também foram confirmados nos bundles do site
(`main-*.js` + `chunk-*.js` de `https://www.univervideo.com/`), onde ficam
`streamingviewBaseUrl` e `endpoints.live.{streamList,watchStream,streamById}`.

### Regras do script

* Nunca grava uma playlist vazia e nunca substitui a atual por falha da API.
* Canais existentes são preservados mesmo quando ficam temporariamente fora do ar.
* Nada é duplicado (nem por URL nem por nome normalizado).
* Todo link gravado é verificado como fluxo HLS ao vivo: manifesto +
  playlist de mídia com segmentos e sem `#EXT-X-ENDLIST`.
* Falhas transitórias (rede/5xx/429) recebem uma nova tentativa antes de o
  canal ficar fora da playlist.
* Cada `tvg-logo` é conferido (status HTTP + assinatura binária da imagem);
  em falha temporária o logo oficial é mantido.
* Gravação atômica (arquivo temporário + `os.replace`).

### Conteúdo atual da página "Ao Vivo" (`br-ao-vivo`)

* 4 canais 24h: Canal Jejum, TV Templo, TV Universal, Rede Aleluia (Rádio).
* 13 programas agendados (Meditação da Palavra em 4 idiomas, Palavra Amiga,
  Prosperidade com Deus, Fogo & Poder, Morning Show, Live FJU, Inteligência e
  Fé, Caminhada da Fé...). Eles só têm sinal no horário de exibição: entram na
  playlist automaticamente quando o fluxo é confirmado no ar.
