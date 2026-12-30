import React, { createContext, useEffect, useState } from 'react';

export const RefreshContext = createContext({ revision: 0, connected: false });

export function RealtimeRefresh({ children }) {
  const [revision, setRevision] = useState(0);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const url = import.meta.env.VITE_SUPABASE_URL;
    const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;
    if (!url || !key?.startsWith('sb_publishable_')) return;

    let timer;
    let disposed = false;
    let client;
    let channel;
    function invalidate() {
      if (disposed || timer !== undefined) return;
      timer = setTimeout(() => {
        timer = undefined;
        setRevision(value => value + 1);
      }, 250);
    }
    async function subscribe() {
      const { createClient } = await import('@supabase/supabase-js');
      if (disposed) return;
      client = createClient(url, key, {
        auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
      });
      channel = client.channel('tirupati-demo-refresh', { config: { private: true } })
        .on('broadcast', { event: 'refresh' }, invalidate)
        .subscribe(status => {
          if (disposed) return;
          const ready = status === 'SUBSCRIBED';
          setConnected(ready);
          if (ready) invalidate();
        });
    }
    void subscribe().catch(() => {
      if (!disposed) setConnected(false);
    });

    return () => {
      disposed = true;
      clearTimeout(timer);
      if (channel) void client.removeChannel(channel);
    };
  }, []);

  return <RefreshContext.Provider value={{ revision, connected }}>{children}</RefreshContext.Provider>;
}
