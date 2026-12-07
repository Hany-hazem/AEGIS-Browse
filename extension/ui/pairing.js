// Pairing screen (brief Task 4 §4.1): gets a one-time code from the background, then polls until a parent confirms.
(async () => {
  const $ = (id) => document.getElementById(id);
  const send = (type) => browser.runtime.sendMessage({ type });
  try {
    const st = await send("pair.status").catch(() => null);
    if (st && st.status === "active") { $("code").textContent = "✓"; $("status").textContent = "Paired" + (st.family_name ? ` with ${st.family_name}` : "") + "."; return; }
    const { code } = await send("pair.start");
    $("code").textContent = code;
    document.title = `AEGIS pairing code: ${code}`;
    $("status").textContent = "Waiting for your parent… (the code works for 10 minutes)";
    const timer = setInterval(async () => {
      const s = await send("pair.status").catch(() => null);
      if (s && s.status === "active") {
        clearInterval(timer);
        $("code").textContent = "✓";
        $("status").textContent = "Paired" + (s.family_name ? ` with ${s.family_name}` : "") + ". You can start browsing.";
      }
    }, 3000);
  } catch (e) {
    $("status").textContent = "Can't reach AEGIS right now. Check the internet connection and reopen this page.";
  }
})();
