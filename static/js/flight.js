// Duplicate-submit guard. A request button does nothing while a request is in flight: its
// handler is skipped while the run is busy or while its own call is still running, and every
// request button is disabled for as long as the run is busy.

export function inFlight(isBusy, handler) {
  let running = false;
  return async (...args) => {
    if (running || isBusy()) return undefined;
    running = true;
    try {
      return await handler(...args);
    } finally {
      running = false;
    }
  };
}

// Every request button carries data-flight; this disables or enables them all at once.
export function setFlightButtons(root, busy) {
  for (const node of root.querySelectorAll("[data-flight]")) node.disabled = busy;
}
