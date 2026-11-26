# Como o FM App roda no Tailscale (e como replicar em outros apps)

Este guia documenta como o **FM App** é exposto via **Tailscale Serve** com HTTPS privado e como replicar exatamente o mesmo padrão em outros projetos.

---

## 1. Como funciona no FM App

O app usa uma arquitetura de **servidor único local + túnel privado Tailscale**:

```text
Celular / Navegador (na mesma tailnet)
        │
        │  HTTPS / WSS (porta 443, TLS automático *.ts.net)
        ▼
  Tailscale Serve  (https://<maquina>.<tailnet>.ts.net)
        │
        │  Proxy reverso local (HTTP/WS)
        ▼
  Backend FastAPI / Uvicorn (127.0.0.1:8420)
        ├── GET  /           → Frontend estático (PWA)
        ├── GET  /api/*      → API REST (protegida por token)
        └── WS   /ws         → WebSocket em tempo real (protegido por token)
```

### Pilares dessa configuração

1. **Bind apenas em `localhost` (`127.0.0.1`)**
   - Em produção (`deploy/fm-app.service`), o servidor sobe com `--host 127.0.0.1 --port 8420`.
   - Nenhuma porta precisa ser aberta no roteador ou no firewall (`ufw`/Windows Firewall). O Tailscale é a única porta de entrada.

2. **Proxy reverso com HTTPS nativo (`tailscale serve`)**
   - Comando usado:
     ```bash
     tailscale serve --bg --https=443 localhost:8420
     ```
   - `--bg` mantém a regra persistente em segundo plano (sobrevive a reinicializações do serviço Tailscale).
   - O Tailscale gera um domínio privado (`https://<maquina>.<tailnet>.ts.net`), emite certificado TLS válido automaticamente (necessário para PWA e Service Worker no iOS/Android) e faz proxy tanto de HTTP quanto de WebSocket (`wss://`).
   - O acesso é **restrito à sua tailnet** (`tailnet only`) — diferente de `tailscale funnel`, que exporia o serviço para a internet pública.

3. **Um único servidor para Frontend + API + WebSocket**
   - No `backend/app/main.py`, o FastAPI serve a API (`/api/*`), o WebSocket (`/ws`) e os arquivos estáticos do frontend (`StaticFiles` montado em `/`).
   - Como tudo sai da mesma origem (`https://<maquina>.<tailnet>.ts.net`), **não há problema de CORS** nem necessidade de configurar dois proxies separados.

4. **Frontend adaptado para HTTPS/WSS dinâmico**
   - No `frontend/core.js`, o WebSocket detecta automaticamente o protocolo da página:
     ```js
     const proto = location.protocol === "https:" ? "wss" : "ws";
     ws = new WebSocket(`${proto}://${location.host}/ws?token=...`);
     ```
   - Chamadas `fetch` e assets usam caminhos relativos à origem (`/api/...`, `/styles.css`), funcionando igual em `http://localhost:8420` (dev) e `https://...ts.net` (Tailscale).

5. **Autenticação própria na aplicação (`API_TOKEN`)**
   - Mesmo estando dentro de uma rede privada Tailscale, `/api/*` e `/ws` exigem `API_TOKEN` (via query `?token=` ou header `X-Token`), guardado no `localStorage` do navegador após o primeiro acesso.

---

## 2. Pré-requisitos (uma vez por conta/máquina)

1. **Na conta Tailscale (painel web):**
   - Habilitar **MagicDNS** e **HTTPS Certificates / Serve** em: `https://login.tailscale.com/f/serve`.
2. **No servidor / PC onde o app roda:**
   - Instalar o Tailscale e autenticar (`tailscale up` no Linux, ou app desktop no Windows).
3. **Nos dispositivos clientes (celular, outro PC):**
   - Instalar o Tailscale, entrar na **mesma conta** e deixar a VPN conectada.

---

## 3. Como replicar em outros apps

Quando você quiser colocar **outros apps** rodando na mesma máquina (ou em outra máquina da sua tailnet), existem duas formas principais:

### Opção A — Porta HTTPS dedicada na mesma máquina (mais simples e sem conflitos)

Ideal quando cada app espera rodar na raiz `/` (SPAs, PWAs com `start_url: "/"`, apps Next.js/Vite padrão).

Supondo um novo app rodando localmente em `127.0.0.1:8000`:

```bash
tailscale serve --bg --https=8443 localhost:8000
```

- URL de acesso: `https://<maquina>.<tailnet>.ts.net:8443`
- Vantagem: não conflita com a porta `443` do `fm-app` e não exige alterar rotas ou `basePath` do novo app.
- Você pode usar outras portas para outros apps (`8444`, `8445`, etc.).

### Opção B — Subpath na porta `443` (`--set-path`)

Ideal para agrupar vários serviços sob a mesma URL sem porta (`https://<maquina>.<tailnet>.ts.net/meu-app`). Inclusive já há um exemplo ativo nesta máquina:

```text
https://desktop-q2edoov.tail952c1e.ts.net (tailnet only)
|-- /          proxy http://localhost:8420
|-- /clipforge proxy http://127.0.0.1:8000
```

Comando para adicionar um subpath:

```bash
tailscale serve --bg --https=443 --set-path /meu-app http://127.0.0.1:8000
```

> **Atenção ao usar `--set-path`:**
> Por padrão, o Tailscale encaminha o subpath ou remove o prefixo conforme a configuração, mas se o frontend do seu app fizer chamadas absolutas como `fetch("/api/...")` ou `<script src="/app.js">`, o navegador vai bater na raiz `/` (que é o `fm-app`), e não em `/meu-app/api/...`.
> Para usar `--set-path` sem dor de cabeça:
> - Use caminhos relativos (`./api/...`) no frontend, **ou**
> - Configure o prefixo base no framework (ex: `base: "/meu-app/"` no Vite, `basePath: "/meu-app"` no Next.js, `root_path="/meu-app"` no FastAPI).

---

## 4. Checklist rápido para qualquer app novo

1. **Suba o app escutando apenas localmente**: `127.0.0.1:<PORTA>` (evite `0.0.0.0` se não quiser expor na LAN).
2. **Sirva frontend + API na mesma origem** (ou configure o proxy do backend para servir os estáticos buildados), evitando problemas de CORS.
3. **Use `wss://` automático no WebSocket** quando `location.protocol === "https:"`.
4. **Adicione autenticação mínima** (token simples ou login) se o app executar ações sensíveis.
5. **Exponha com Tailscale Serve**:
   ```bash
   # Porta dedicada (zero atrito):
   tailscale serve --bg --https=8443 localhost:<PORTA>

   # OU subpath na 443 (exige app preparado para prefixo):
   tailscale serve --bg --https=443 --set-path /<nome> http://127.0.0.1:<PORTA>
   ```
6. **Confira a URL e teste no celular** (com o Tailscale ligado no celular):
   ```bash
   tailscale serve status
   ```

---

## 5. Comandos úteis de gerenciamento

```bash
# Ver todas as rotas/portas expostas atualmente
tailscale serve status

# Remover apenas um subpath específico
tailscale serve --https=443 --set-path /meu-app off

# Remover uma porta HTTPS específica
tailscale serve --https=8443 off

# Limpar TODAS as regras de tailscale serve da máquina
tailscale serve reset
```
