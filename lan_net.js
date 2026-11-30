(() => {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const wsUrl = `${proto}//${location.host}/ws`;
  let ws = null;
  let retryTimer = null;

  function connect() {
    try {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => {
        window.DELTA_LAN_CONNECTED = true;
        if (typeof window.DELTA_UPDATE_LAN_BADGE === 'function') window.DELTA_UPDATE_LAN_BADGE();
      };
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (typeof window.DELTA_ON_NET_MSG === 'function') window.DELTA_ON_NET_MSG(msg);
        } catch (e) {}
      };
      ws.onclose = () => {
        window.DELTA_LAN_CONNECTED = false;
        if (typeof window.DELTA_UPDATE_LAN_BADGE === 'function') window.DELTA_UPDATE_LAN_BADGE();
        clearTimeout(retryTimer);
        retryTimer = setTimeout(connect, 2500);
      };
      ws.onerror = () => { try { ws.close(); } catch (e) {} };
    } catch (e) {}
  }

  window.DELTA_SEND_LAN = (payload) => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      try { ws.send(JSON.stringify(payload)); } catch (e) {}
    }
  };

  window.addEventListener('load', connect);
})();
