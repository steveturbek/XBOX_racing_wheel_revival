// Wheel connection over Web Serial, shared by the pages in web/
//
// Messages are one JSON object per line (see README "Wheel ↔ browser messages")
//   Pico -> browser: {"steer":-412,"raw":21000,"power":0.35}
//                    steer: -1000 (full left) to 1000 (full right)
//                    power: what the motor got, -1 to 1, after the Pico's damper and limits
//   browser -> Pico: {"force":-300}               -1000 (pull left) to 1000 (pull right)
//
// Use from a page:
//   <script src="wheel-serial.js"></script>
//   wheel.onStatus = (text) => ...   connection messages, to show on the page
//   wheel.connect()                  call from a button click: Chrome asks which port
//   wheel.connected                  true while wheel messages arrive
//   wheel.steer                      latest steering
//   wheel.power                      latest motor power from the Pico (null if not sent)
//   wheel.setForce(force)            call every frame. If the page stops calling it (tab
//                                    hidden, game paused), the wheel gets 0
// On load it reconnects to a port picked before, without asking.

const wheel = (() => {
  const SEND_EVERY_MS = 20; // the Pico stops the motor after 200ms without a command
  const FORCE_STALE_MS = 100; // a force older than this is replaced by 0
  const CIRCUITPYTHON_USB_VENDOR = 0x239a; // limits Chrome's port list to CircuitPython boards

  const api = {
    connected: false,
    steer: 0,
    power: null,
    onStatus: () => {},
    connect,
    setForce,
  };

  let port, reader, writer, reading;
  let searching = false;
  let force = 0;
  let forceSetAt = -Infinity;
  const encoder = new TextEncoder();

  window.addEventListener("load", autoConnect);
  setInterval(sendForce, SEND_EVERY_MS);

  function setForce(value) {
    force = Math.round(Math.max(-1000, Math.min(1000, value)));
    forceSetAt = performance.now();
  }

  // Chrome remembers the Pico as one USB device, so it lists both its serial ports, and
  // forgetting one forgets both. So never call forget(): try each and keep the one that sends
  // wheel messages. The console port has come first in Chrome's list, so start from the end
  async function autoConnect() {
    if (!("serial" in navigator)) return api.onStatus("Web Serial needs Chrome");
    const ports = await navigator.serial.getPorts();
    if (ports.length === 0) return; // nothing picked yet: wait for Connect
    searching = true;
    api.onStatus("Looking for the wheel…");
    for (const candidate of ports.reverse()) {
      try {
        if (await openWheelPort(candidate)) break;
      } catch {} // couldn't open it (another tab may have it): try the next
    }
    searching = false;
    if (!api.connected) showNoMessages();
  }

  async function connect() {
    if (!("serial" in navigator)) return api.onStatus("Web Serial needs Chrome");
    if (searching) return;
    searching = true;
    try {
      const picked = await navigator.serial.requestPort({ filters: [{ usbVendorId: CIRCUITPYTHON_USB_VENDOR }] });
      if (!(await openWheelPort(picked))) showNoMessages();
    } catch (error) {
      api.onStatus(error.message); // no port picked, or the port is in use
    }
    searching = false;
  }

  // Open a port and keep it if wheel messages arrive within 2 seconds; otherwise close it.
  // The console port never sends them, and neither does the data port if code.py has stopped
  async function openWheelPort(candidate) {
    await candidate.open({ baudRate: 115200 }); // USB serial ignores the speed, but Chrome requires one
    port = candidate;
    writer = port.writable.getWriter();
    reading = readLines();
    for (let waited = 0; waited < 2000 && !api.connected; waited += 100) {
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    if (api.connected) {
      api.onStatus("Wheel connected");
      return true;
    }
    await reader.cancel(); // ends readLines
    await reading;
    writer.releaseLock();
    writer = null;
    await port.close();
    return false;
  }

  function showNoMessages() {
    api.onStatus(
      "No wheel messages. Click Connect and pick the other Pico port (the higher number). " +
        "Still nothing? Check that code.py is running and that no other tab has the wheel open."
    );
  }

  async function readLines() {
    reader = port.readable.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop(); // keep the incomplete last line for next time
        for (const line of lines) handleLine(line);
      }
    } catch (error) {
      api.onStatus("Disconnected (" + error.message + ") Reload to reconnect.");
      writer = null;
    } finally {
      reader.releaseLock();
      api.connected = false;
    }
  }

  function handleLine(line) {
    try {
      const message = JSON.parse(line);
      if (typeof message?.steer === "number") {
        api.steer = message.steer;
        api.power = typeof message.power === "number" ? message.power : null;
        api.connected = true;
      }
    } catch {} // cut-off or garbled line: drop it
  }

  async function sendForce() {
    // Only send once wheel messages have arrived, so commands never go to the console port
    if (!writer || !api.connected) return;
    const fresh = performance.now() - forceSetAt < FORCE_STALE_MS;
    try {
      await writer.write(encoder.encode(JSON.stringify({ force: fresh ? force : 0 }) + "\n"));
    } catch {
      writer = null; // port closed
    }
  }

  return api;
})();
