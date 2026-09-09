
        const form = document.getElementById('loginForm');
        const btn = document.getElementById('loginBtn');
        const msg = document.getElementById('msg');

        function showMsg(text, cls) {
            msg.className = 'msg ' + cls;
            msg.textContent = text;
        }

        function resetBtn() {
            btn.disabled = false;
            btn.textContent = '🔐 Admin Girişi Yap';
        }

        function goPanel() {
            const tok = localStorage.getItem('token') || document.cookie.match(/(^|;\s*)token=([^;]*)/)?.[2];
            if (tok) {
                showMsg('Yönlendiriliyor...', 'msg-info');
                setTimeout(() => { window.location.href = '/admin/dashboard'; }, 300);
            } else {
                showMsg('Önce giriş yapmalısınız.', 'msg-error');
            }
            return false;
        }

        // Zaten admin token'ı varsa direkt panele git
        (function () {
            const tok = localStorage.getItem('token');
            if (!tok) return;
            showMsg('Mevcut oturum kontrol ediliyor...', 'msg-info');
            fetch('/api/admin/stats', { headers: { Authorization: 'Bearer ' + tok } })
                .then(r => { if (r.status === 200) window.location.href = '/admin'; })
                .catch(() => {});
        })();

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner"></span>Giriş yapılıyor...';
            msg.className = 'msg';

            const email = document.getElementById('email').value.trim();
            const password = document.getElementById('password').value;

            try {
                // 1) Normal giriş
                const res = await fetch('/api/authentication/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email, password })
                });
                const body = await res.json().catch(() => ({}));

                if (res.status !== 200 || !body.token) {
                    const hata = body.error ? body.error : 'E-posta veya şifre hatalı';
                    showMsg('❌ ' + hata, 'msg-error');
                    resetBtn();
                    return;
                }

                // 2) Admin rolü doğrulaması (sunucu tarafı)
                const chk = await fetch('/api/admin/stats', {
                    headers: { Authorization: 'Bearer ' + body.token }
                });

                if (chk.status !== 200) {
                    showMsg('⛔ Bu hesabın admin yetkisi yok. Yönetici ile iletişime geçin.', 'msg-error');
                    resetBtn();
                    return;
                }

                // 3) Başarılı: token'ı kaydet ve panele yönlendir
                localStorage.setItem('token', body.token);
                if (body.name) localStorage.setItem('userName', body.name);
                if (body.email) localStorage.setItem('userEmail', body.email);
                // Admin web paneli cookie'den okuyor
                document.cookie = 'token=' + encodeURIComponent(body.token) + ';path=/;max-age=86400';
                showMsg('✅ Admin girişi başarılı, panele yönlendiriliyorsunuz...', 'msg-info');
                setTimeout(() => { window.location.href = '/admin'; }, 600);

            } catch (err) {
                showMsg('❌ Sunucuya ulaşılamadı: ' + err.message, 'msg-error');
                resetBtn();
            }
        });
    