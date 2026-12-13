/* When the globe may say the tsunami threat is over.
   Matches the live tracker: event_tracker.NO_TSUNAMI_MIN_BUOYS = 3, and a buoy
   is quiet only after its watch window (dart_live.WINDOW_AFTER_MIN = 90).
   Replay files store each buoy's final status, so the window is applied here
   too — a buoy that ended quiet must not count before that window closes. */
(function (root) {
  var WATCH_AFTER_H = 1.5;
  var NO_TSUNAMI_MIN = 3;

  function windowEnd(b) {
    return b.predicted_arrival_h + WATCH_AFTER_H;
  }
  function confirmedNow(b, t) {
    return b.status === "confirmed" && b.known_by_h != null && t >= b.known_by_h;
  }
  function quietNow(b, t) {
    return b.status === "no_signal" && b.predicted_arrival_h != null && t >= windowEnd(b);
  }
  function inPlay(b, t) {
    if (!b || b.status === "no_data" || b.predicted_arrival_h == null) return false;
    if (confirmedNow(b, t) || quietNow(b, t)) return false;
    return t < windowEnd(b);
  }
  function allClear(buoys, t) {
    buoys = buoys || [];
    for (var i = 0; i < buoys.length; i++) if (confirmedNow(buoys[i], t)) return false;
    var n = 0;
    for (var j = 0; j < buoys.length; j++) if (quietNow(buoys[j], t)) n++;
    return n >= NO_TSUNAMI_MIN;
  }
  /* Map colour. A slow-data "possible" is not a confirmation and not a quiet pass. */
  function buoyVisual(b, t) {
    if (confirmedNow(b, t)) return "confirmed";
    if (b.status === "possible") {
      var known = b.known_by_h != null ? b.known_by_h : b.predicted_arrival_h;
      if (known != null && t >= known) return "possible";
    }
    if (b.status === "no_data") return (b.predicted_arrival_h != null && t >= windowEnd(b)) ? "nodata" : "idle";
    if (b.predicted_arrival_h == null) return "idle";
    if (t >= b.predicted_arrival_h - 0.25 && t < windowEnd(b)) return "watch";
    if (t >= windowEnd(b)) return "quiet";
    return "idle";
  }

  root.globeRules = {
    WATCH_AFTER_H: WATCH_AFTER_H,
    NO_TSUNAMI_MIN: NO_TSUNAMI_MIN,
    windowEnd: windowEnd,
    confirmedNow: confirmedNow,
    quietNow: quietNow,
    inPlay: inPlay,
    allClear: allClear,
    buoyVisual: buoyVisual
  };
})(typeof window !== "undefined" ? window : globalThis);
