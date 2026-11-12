function initWebSocket() {
    const wsSocket = io({
        transports: ['websocket', 'polling'],
        query: {
            token: localStorage.getItem('token') || localStorage.getItem('access_token') || ''
        }
    });

    wsSocket.on('connect', () => {
        const statusText = document.getElementById('statusText');
        const statusDot = document.getElementById('statusDot');
        if (statusText) statusText.textContent = 'Canlı veri akışı aktif';
        if (statusDot) statusDot.style.background = '#22c55e';
    });

    wsSocket.on('disconnect', () => {
        const statusText = document.getElementById('statusText');
        const statusDot = document.getElementById('statusDot');
        if (statusText) statusText.textContent = 'Bağlantı kesildi';
        if (statusDot) statusDot.style.background = '#ef4444';
    });

    wsSocket.on('sensor_update', (data) => {
        const reading = data.reading || data;
        const el = (id) => document.getElementById(id);
        if (el('tempValue') && reading.temperature !== undefined)
            el('tempValue').textContent = reading.temperature + '°C';
        if (el('moistureValue') && reading.soil_moisture !== undefined)
            el('moistureValue').textContent = reading.soil_moisture + '%';
        if (el('humidityValue') && reading.humidity !== undefined)
            el('humidityValue').textContent = reading.humidity + '%';
        if (el('phValue') && reading.ph !== undefined)
            el('phValue').textContent = reading.ph;

        if (trendChart) {
            const ts = data.timestamp || reading.timestamp;
            const now = ts ? new Date(ts).toLocaleTimeString('tr-TR', {
                hour: '2-digit',
                minute: '2-digit',
            }) : new Date().toLocaleTimeString('tr-TR', {
                hour: '2-digit',
                minute: '2-digit',
            });
            trendChart.data.labels.push(now);
            trendChart.data.datasets[0].data.push(reading.temperature || 0);
            trendChart.data.datasets[1].data.push(reading.soil_moisture || 0);
            trendChart.data.datasets[2].data.push(reading.humidity || 0);

            if (trendChart.data.labels.length > 30) {
                trendChart.data.labels.shift();
                trendChart.data.datasets.forEach((ds) => ds.data.shift());
            }
            trendChart.update('none');
        }
    });

    wsSocket.on('alert', (data) => {
        showToastNotification({
            title: 'Tarla Uyarısı',
            message: data.message || 'Yeni bir uyarı geldi',
        });

        const badge = document.getElementById('bellBadge');
        if (badge) {
            badge.style.display = 'inline-block';
            badge.textContent = parseInt(badge.textContent || '0') + 1;
        }
    });
}
