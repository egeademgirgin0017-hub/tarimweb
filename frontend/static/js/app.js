/* TOPRAK - Main JavaScript */
(function() {
    "use strict";

    // API helper
    const API = {
        baseUrl: "/api",
        
        async request(endpoint, options = {}) {
            const token = localStorage.getItem("token");
            const headers = {
                "Content-Type": "application/json",
                ...options.headers
            };
            
            if (token) {
                headers["Authorization"] = `Bearer ${token}`;
            }
            
            const response = await fetch(`${this.baseUrl}${endpoint}`, {
                ...options,
                headers
            });
            
            const data = await response.json();
            
            if (!response.ok) {
                throw new Error(data.error || "İstek başarısız");
            }
            
            return data;
        },
        
        get(endpoint) {
            return this.request(endpoint, { method: "GET" });
        },
        
        post(endpoint, body) {
            return this.request(endpoint, {
                method: "POST",
                body: JSON.stringify(body)
            });
        },
        
        patch(endpoint, body) {
            return this.request(endpoint, {
                method: "PATCH",
                body: JSON.stringify(body)
            });
        },
        
        delete(endpoint) {
            return this.request(endpoint, { method: "DELETE" });
        }
    };

    // Toast notifications
    function showToast(message, type = "info") {
        const toast = document.createElement("div");
        toast.className = `toast toast-${type}`;
        toast.textContent = message;
        toast.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            padding: 12px 20px;
            border-radius: 8px;
            color: white;
            font-weight: 500;
            z-index: 10000;
            animation: slideIn 0.3s ease;
            background: ${type === "success" ? "#4caf50" : type === "error" ? "#c1523c" : "#5b9bd5"};
        `;
        document.body.appendChild(toast);
        
        setTimeout(() => {
            toast.style.animation = "slideOut 0.3s ease";
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // Dark Mode
    function initTheme() {
        const savedTheme = localStorage.getItem("theme") || "light";
        document.documentElement.setAttribute("data-theme", savedTheme);
        updateThemeButton(savedTheme);
    }

    function toggleTheme() {
        const currentTheme = document.documentElement.getAttribute("data-theme");
        const newTheme = currentTheme === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", newTheme);
        localStorage.setItem("theme", newTheme);
        updateThemeButton(newTheme);
    }

    function updateThemeButton(theme) {
        const btn = document.getElementById("themeToggle");
        if (btn) {
            btn.textContent = theme === "dark" ? "☀️" : "🌙";
        }
    }

    function addThemeToggle() {
        if (document.getElementById("themeToggle")) return;
        const btn = document.createElement("button");
        btn.id = "themeToggle";
        btn.className = "theme-toggle";
        btn.onclick = toggleTheme;
        btn.setAttribute("aria-label", "Tema değiştir");
        const theme = document.documentElement.getAttribute("data-theme");
        btn.textContent = theme === "dark" ? "☀️" : "🌙";
        document.body.appendChild(btn);
    }

    // Format date
    function formatDate(dateString) {
        if (!dateString) return "-";
        const date = new Date(dateString);
        return date.toLocaleDateString("tr-TR", {
            day: "2-digit",
            month: "2-digit",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit"
        });
    }

    // Format number
    function formatNumber(value, decimals = 1) {
        if (value === null || value === undefined) return "-";
        return Number(value).toFixed(decimals);
    }

    // Check auth
    function isAuthenticated() {
        return !!localStorage.getItem("token");
    }

    // Redirect if not authenticated
    function requireAuth() {
        if (!isAuthenticated()) {
            window.location.href = "/login";
            return false;
        }
        return true;
    }

    // Logout
    function logout() {
        localStorage.removeItem("token");
        localStorage.removeItem("userName");
        localStorage.removeItem("userEmail");
        window.location.href = "/login";
    }

    // Expose globally
    window.TOPRAK = {
        API,
        showToast,
        formatDate,
        formatNumber,
        isAuthenticated,
        requireAuth,
        logout,
        initTheme,
        toggleTheme,
        addThemeToggle
    };

    // Initialize theme on load
    document.addEventListener("DOMContentLoaded", () => {
        initTheme();
        addThemeToggle();
    });

    // Add animation keyframes
    const style = document.createElement("style");
    style.textContent = `
        @keyframes slideIn {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
        @keyframes slideOut {
            from { transform: translateX(0); opacity: 1; }
            to { transform: translateX(100%); opacity: 0; }
        }
    `;
    document.head.appendChild(style);
})();
