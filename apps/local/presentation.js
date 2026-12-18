/* Display formatting & raster export helpers. Pure presentation — never mutates source observations. */
(function (root) {
  "use strict";

  const P = {
    ticks(low, high) {
      if (!Number.isFinite(low) || !Number.isFinite(high) || low >= high) {
        return [];
      }
      const raw = (high - low) / 4;
      const base = 10 ** Math.floor(Math.log10(raw));
      const step = [1, 2, 2.5, 5, 10].find((x) => x >= raw / base) * base;
      const ticks = [];
      for (
        let i = Math.ceil(low / step - 1e-10);
        i <= Math.floor(high / step + 1e-10) && ticks.length < 12;
        i += 1
      ) {
        ticks.push(Number((i * step).toPrecision(12)));
      }
      return ticks;
    },

    tickLabel(value) {
      return new Intl.NumberFormat("en-US", { maximumFractionDigits: 10 }).format(
        Object.is(value, -0) ? 0 : value
      );
    },

    date(iso) {
      return new Intl.DateTimeFormat("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        timeZone: "UTC",
      }).format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));
    },

    period(iso, frequency) {
      const d = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
      if (String(frequency).startsWith("Weekly") || String(frequency).startsWith("Daily")) {
        return P.date(iso);
      }
      if (String(frequency).startsWith("Quarterly")) {
        return `Q${Math.floor(d.getUTCMonth() / 3) + 1} ${d.getUTCFullYear()}`;
      }
      if (String(frequency).startsWith("Annual")) {
        return String(d.getUTCFullYear());
      }
      return new Intl.DateTimeFormat("en-US", {
        month: "short",
        year: "numeric",
        timeZone: "UTC",
      }).format(d);
    },

    timestamp(iso) {
      return new Intl.DateTimeFormat("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZone: "UTC",
        timeZoneName: "short",
      }).format(new Date(iso));
    },

    digits(record, value) {
      if (record.calculation !== "level") {
        return value !== 0 && Math.abs(value) < 0.005 ? 6 : 2;
      }
      if (record.series_id === "CES0000000001") {
        return 0;
      }
      if (["UNRATE", "LNS14000000"].includes(record.series_id)) {
        return 1;
      }
      return 3;
    },

    number(value, record) {
      if (value === null || value === undefined) {
        return "Missing";
      }
      const digits = P.digits(record, value);
      return new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }).format(
        Object.is(value, -0) ? 0 : value
      );
    },

    footnotes(rows) {
      return (rows || []).map((x) => x.text?.trim()).filter(Boolean).join(" ") || "No footnotes";
    },

    status(row) {
      if (row.value !== null && row.value !== undefined) {
        return "Observed";
      }
      return row.status === "insufficient_history" ? "Insufficient history" : "Missing";
    },

    rounding(record, value) {
      const d = P.digits(record, value);
      return (
        `Display rounds to at most ${d} decimal ${d === 1 ? "place" : "places"} ` +
        `(max rounding tolerance ${0.5 * 10 ** -d} in stated units). ` +
        "Full floating-point and original string precision are preserved in Excel/CSV exports."
      );
    },

    downloadBlob(blob, filename) {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    },

    async exportSvgAsPng(svgString, filename) {
      const img = new Image();
      img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svgString)}`;
      await img.decode();
      const canvas = document.createElement("canvas");
      canvas.width = (img.naturalWidth || 1200) * 2;
      canvas.height = (img.naturalHeight || 650) * 2;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob((blob) => {
        if (blob) {
          P.downloadBlob(blob, filename);
        }
      }, "image/png");
    },

    getToken() {
      if (typeof window === "undefined" || !window.sessionStorage) {
        return "";
      }
      try {
        return window.sessionStorage.getItem("econ_research_token") || "";
      } catch (_err) {
        return "";
      }
    },

    setToken(rawValue) {
      if (typeof window === "undefined" || !window.sessionStorage) {
        return "";
      }
      let cleaned = String(rawValue || "").trim();
      const hashIdx = cleaned.indexOf("token=");
      if (hashIdx !== -1) {
        cleaned = cleaned.slice(hashIdx + 6).split("&")[0].trim();
      }
      try {
        if (cleaned) {
          window.sessionStorage.setItem("econ_research_token", cleaned);
        } else {
          window.sessionStorage.removeItem("econ_research_token");
        }
      } catch (_err) {
        /* ignore storage restrictions */
      }
      return cleaned;
    },

    promptForToken() {
      if (typeof document === "undefined" || document.getElementById("sessionAuthBanner")) {
        return;
      }
      const banner = document.createElement("div");
      banner.id = "sessionAuthBanner";
      banner.className = "auth-banner";
      banner.setAttribute("role", "region");
      banner.setAttribute("aria-label", "Local session authentication");

      const label = document.createElement("span");
      label.className = "auth-banner-text";
      label.textContent =
        "Session token required: open the #token=... launch URL printed in your server terminal, or paste the token here:";

      const form = document.createElement("form");
      form.className = "auth-banner-form";

      const input = document.createElement("input");
      input.type = "password";
      input.className = "auth-banner-input";
      input.placeholder = "Paste console token or #token=... URL";
      input.autocomplete = "off";
      input.required = true;

      const btn = document.createElement("button");
      btn.type = "submit";
      btn.textContent = "Authenticate";

      form.append(input, btn);
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        if (P.setToken(input.value)) {
          window.location.reload();
        }
      });

      banner.append(label, form);
      if (document.body) {
        document.body.prepend(banner);
      } else {
        document.addEventListener("DOMContentLoaded", () => document.body.prepend(banner), { once: true });
      }
    },
  };

  if (typeof window !== "undefined" && typeof document !== "undefined") {
    const rawHash = window.location.hash ? window.location.hash.slice(1) : "";
    if (rawHash) {
      const params = new URLSearchParams(rawHash);
      const urlToken = params.get("token");
      if (urlToken) {
        P.setToken(urlToken);
        params.delete("token");
        const remaining = params.toString();
        const cleanUrl =
          window.location.pathname + window.location.search + (remaining ? `#${remaining}` : "");
        window.history.replaceState(null, "", cleanUrl);
      }
    }

    if (typeof window.fetch === "function") {
      const nativeFetch = window.fetch.bind(window);
      window.fetch = async function (input, init) {
        let urlStr = "";
        if (typeof input === "string") {
          urlStr = input;
        } else if (input && typeof input.url === "string") {
          urlStr = input.url;
        }
        const isLocalProtected =
          urlStr.startsWith("/api/") ||
          urlStr.startsWith("/download/") ||
          urlStr.startsWith(`${window.location.origin}/api/`) ||
          urlStr.startsWith(`${window.location.origin}/download/`);

        let nextInit = init;
        if (isLocalProtected) {
          const tok = P.getToken();
          if (tok) {
            const headers = new Headers((init && init.headers) || (input instanceof Request ? input.headers : undefined));
            if (!headers.get("X-Research-Token")) {
              headers.set("X-Research-Token", tok);
            }
            nextInit = Object.assign({}, init, { headers });
          }
        }

        const resp = await nativeFetch(input, nextInit);
        if (isLocalProtected && (resp.status === 401 || resp.status === 403)) {
          P.promptForToken();
        }
        return resp;
      };
    }
  }

  if (typeof module !== "undefined") {
    module.exports = P;
  } else {
    root.ResearchPresentation = P;
  }
})(globalThis);
