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
* Nada é duplicado: uma entrada por URL e uma por canal (slug). Quando a API
  devolve o mesmo nome oficial para streams distintos (slug diferente), os dois
  são mantidos — os nomes nunca são inventados.
* Todo link vem de fonte oficial (`watch-stream/<slug>` ou a fileira da página
  "Ao Vivo") e é testado no servidor HLS: manifesto + playlist de mídia com
  segmentos e sem `#EXT-X-ENDLIST`.
* Programas agendados fora do horário (HTTP 404/410 ou master sem playlist de
  mídia) entram na playlist com o endereço oficial do site, para funcionarem
  na hora da exibição; o log marca cada um como `[AGENDADO]`.
* URLs antigas de canais já existentes são atualizadas para o endereço oficial
  atual quando a antiga deixa de responder (as URLs dos programas têm data no
  caminho, ex.: `.../tvtemplouniver16121/master.m3u8` = 16/12).
* Falhas transitórias (rede/5xx/429) recebem uma nova tentativa antes de o
  canal ficar fora da playlist.
* Cada `tvg-logo` é conferido (status HTTP + assinatura binária da imagem);
  em falha temporária o logo oficial é mantido.
* Gravação atômica (arquivo temporário + `os.replace`).

### Conteúdo atual da página "Ao Vivo" (`br-ao-vivo`)

A página é montada pelo page builder em quatro fileiras (total de 19 canais):

* **Canais Ao Vivo 24h Gratuitos (4):** Canal Jejum, TV Templo, TV Universal,
  Rede Aleluia (Rádio).
* **Reuniões (1):** Estudo da Palavra de Deus (20h).
* **Programas (8):** Fala Que Eu Te Escuto (0h45) (2 entradas), Morning Show
  (7h), Inteligência e Fé com Renato Cardoso (8h), Fogo & Poder (11h), Palavra
  Amiga (12h), Live FJU (16h), Palavra Amiga (23h).
* **Outros idiomas (6):** Escola da Fé Inteligente (17h30), Escola da Fé -
  Holanda (19h30), Escola da Fé (19h30), Escola da Fé - Inglaterra (19h30),
  Estudo da Palavra de Deus (20h), Estudo da Palavra de Deus | Argentina (20h).

Os 15 programas agendados só têm sinal no horário de exibição: o detalhe
`watch-stream/<slug>` devolve `hls_url: null` enquanto o programa está fora do
ar, e o endereço HLS vem da fileira do page builder (caminho com a data do dia,
ex.: `programas1612` = 16/12). O script grava esse endereço oficial mesmo antes
da exibição — ele passa a responder no horário — e o atualiza a cada execução.

Dois títulos oficiais se repetem na API porque são streams distintos (slug,
logotipo e URL diferentes), exatamente como aparecem no site:

* **Fala Que Eu Te Escuto (0h45)** — exibições de hoje (`programas1612`) e de
  amanhã (`programas1712`);
* **Estudo da Palavra de Deus (20h)** — transmissão em português
  (`templo1612`) e em espanhol (`tsespanhol1612`, fileira "Outros idiomas").
