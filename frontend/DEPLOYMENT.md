# Guía de Despliegue en Producción (Frontend Vue 3 + Vite 8)

Esta guía resume la configuración recomendada para servir `frontend/dist/` detrás de **Nginx** o **Cloudflare Pages / Cloudflare Proxy** junto con el backend Django (`/api/v1/`).

---

## 1. Estrategia de caché HTTP

| Ruta | Header recomendado | Motivo |
| :--- | :--- | :--- |
| `/assets/*` | `Cache-Control: public, max-age=31536000, immutable` | Todos los JS/CSS llevan hash de contenido generado por Vite/Rolldown (`vendor-vue-*.js`, `vendor-query-*.js`, `index-*.js`). |
| `/index.html` y `/` | `Cache-Control: no-cache, must-revalidate` | Garantiza que el navegador valide siempre el último despliegue y apunte a los nuevos hashes de `/assets/*`. |
| `/images/*`, `/logo-jyt.jpg`, `/favicon.svg` | `Cache-Control: public, max-age=604800` | Caché de 7 días (cambiar nombre o usar query de versión si se reemplazan). |

---

## 2. Compresión Brotli y Gzip

- **Cloudflare:** activa **Brotli** en *Speed → Optimization → Content Optimization* (Cloudflare comprime automáticamente JS, CSS, HTML y SVG en el borde).
- **Nginx:** habilita `gzip` (y `brotli` si el módulo `ngx_brotli` está instalado):

```nginx
gzip on;
gzip_vary on;
gzip_min_length 1024;
gzip_types text/plain text/css application/javascript application/json image/svg+xml;
```

---

## 3. Fallback SPA (`vue-router` con `createWebHistory`)

### Nginx (frontend estático + proxy a Django)

```nginx
server {
    listen 80;
    server_name tu-dominio.pe;
    root /var/www/sunat-auto/dist;
    index index.html;

    # API y Admin hacia Gunicorn (Django)
    location ~ ^/(api|admin|static)/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Assets con hash: caché inmutable 1 año
    location /assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
        try_files $uri =404;
    }

    # index.html sin caché persistente
    location = /index.html {
        add_header Cache-Control "no-cache, must-revalidate";
    }

    # Fallback SPA para /, /login, /app/*
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### Cloudflare Pages (`public/_headers` y `public/_redirects`)

Si despliegas el frontend en Cloudflare Pages:
- `_redirects`: `/* /index.html 200`
- `_headers`:
  ```text
  /assets/*
    Cache-Control: public, max-age=31536000, immutable

  /index.html
    Cache-Control: no-cache, must-revalidate
  ```

---

## 4. Cabeceras de seguridad recomendadas en el borde

```text
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Strict-Transport-Security: max-age=31536000; includeSubDomains
```

---

## 5. Variables de entorno del build

- Solo usar prefijo `VITE_*` para valores **públicos** (actualmente únicamente `VITE_API_BASE_URL`, opcional; por defecto `/api/v1`).
- Nunca colocar claves de SUNAT, `GEMINI_API_KEY` ni `ENCRYPTION_KEY` en variables `VITE_*`.
