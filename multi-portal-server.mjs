import http from 'node:http';

/**
 * MedNexora Multi-Portal Localhost Router
 * 
 * Separates localhost endpoints for individual roles while keeping all backend
 * APIs, authentication, and database records unified and fully interlinked:
 * 
 * - Port 3000: Patient Portal & Care Navigation (strictly patient usage)
 * - Port 3001: Doctor Portal (dedicated clinical queue & emergency desk)
 * - Port 3002: Administrative Console (system governance & directory controls)
 */

function createPortalProxy(port, defaultTarget, portalName) {
  const server = http.createServer((req, res) => {
    // If accessing root or general login on this portal, redirect to dedicated login
    if (req.url === '/' || req.url === '/login') {
      res.writeHead(302, { Location: defaultTarget });
      res.end();
      return;
    }

    const options = {
      hostname: '127.0.0.1',
      port: 3000,
      path: req.url,
      method: req.method,
      headers: {
        ...req.headers,
        host: req.headers.host,
        'x-forwarded-host': req.headers.host,
        'x-forwarded-port': String(port),
        'x-forwarded-proto': 'http',
      },
    };

    const proxyReq = http.request(options, (proxyRes) => {
      res.writeHead(proxyRes.statusCode, proxyRes.headers);
      proxyRes.pipe(res, { end: true });
    });

    proxyReq.on('error', (err) => {
      res.writeHead(502, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end(`MedNexora ${portalName} Gateway: Next.js frontend is starting up on port 3000... (${err.message})`);
    });

    req.pipe(proxyReq, { end: true });
  });

  // Handle WebSocket upgrade for Next.js Fast Refresh (HMR)
  server.on('upgrade', (req, socket) => {
    const proxyReq = http.request({
      hostname: '127.0.0.1',
      port: 3000,
      path: req.url,
      method: req.method,
      headers: req.headers,
    });
    proxyReq.on('upgrade', (proxyRes, proxySocket) => {
      socket.write(`HTTP/1.1 101 Switching Protocols\r\n` +
        Object.entries(proxyRes.headers).map(([k, v]) => `${k}: ${v}`).join('\r\n') +
        '\r\n\r\n');
      proxySocket.pipe(socket);
      socket.pipe(proxySocket);
    });
    proxyReq.on('error', () => {
      socket.destroy();
    });
    proxyReq.end();
  });

  server.listen(port, '0.0.0.0', () => {
    console.log(`[MedNexora] ${portalName} active at http://localhost:${port}`);
  });

  return server;
}

createPortalProxy(3001, '/doctor/login', 'Doctor Portal');
createPortalProxy(3002, '/admin/login', 'Administrative Console');
createPortalProxy(3003, '/receptionist/login', 'Receptionist Portal');
