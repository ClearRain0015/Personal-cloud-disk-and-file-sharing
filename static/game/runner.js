(() => {
    const root = document.querySelector('[data-runner]');
    if (!root) return;
    const canvas = root.querySelector('canvas');
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const form = root.querySelector('[data-launch]');
    const launch = form.querySelector('button');
    const select = form.elements.namedItem('item');
    const moves = [...root.querySelectorAll('[data-move]')];
    const stop = root.querySelector('[data-stop]');
    const betweenRuns = [...root.querySelectorAll('[data-between-runs]')];
    const status = root.querySelector('[data-status]');
    const sprite = new Image();
    sprite.src = root.dataset.sprite;
    sprite.addEventListener('load', () => { if (phase !== 'playing') draw(0); });
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const width = canvas.width;
    const height = canvas.height;
    let game = null;
    let path = [];
    let lane = 1;
    let nextLane = 1;
    let score = 0;
    let earned = 0;
    let shield = false;
    let phase = 'idle';
    let started = 0;
    let frame = 0;

    function draw(progress) {
        const bg = ctx.createLinearGradient(0, 0, 0, height);
        bg.addColorStop(0, '#122e3a');
        bg.addColorStop(1, '#244a52');
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, width, height);
        ctx.fillStyle = '#1a353d';
        ctx.beginPath();
        ctx.moveTo(242, 55); ctx.lineTo(478, 55); ctx.lineTo(705, height); ctx.lineTo(15, height);
        ctx.closePath(); ctx.fill();
        for (let i = 0; i <= 3; i++) {
            ctx.strokeStyle = i === 0 || i === 3 ? '#76b5a9' : '#42706f';
            ctx.lineWidth = i === 0 || i === 3 ? 3 : 2;
            ctx.beginPath();
            ctx.moveTo(242 + 236 * i / 3, 55);
            ctx.lineTo(15 + 690 * i / 3, height);
            ctx.stroke();
        }
        function xFor(track, y) {
            const spread = 236 + (690 - 236) * (y - 55) / (height - 55);
            return width / 2 + (track - 1) * spread / 3;
        }
        for (let n = 6; n >= 0 && game && phase === 'playing'; n--) {
            const row = game.rows[path.length + n];
            if (!row) continue;
            const y = 316 - (n + 1 - progress) * 37;
            const size = 8 + y / 21;
            const [coin, hazard] = row;
            if (hazard >= 0) {
                const x = xFor(hazard, y);
                ctx.fillStyle = '#693c4c';
                ctx.fillRect(x - size * 1.4, y - size * .68, size * 2.8, size * 1.35);
                ctx.strokeStyle = '#ff9a8d'; ctx.lineWidth = 3;
                ctx.strokeRect(x - size * 1.4, y - size * .68, size * 2.8, size * 1.35);
                ctx.beginPath();
                ctx.moveTo(x - size * .45, y - size * .35); ctx.lineTo(x + size * .45, y + size * .35);
                ctx.moveTo(x + size * .45, y - size * .35); ctx.lineTo(x - size * .45, y + size * .35);
                ctx.stroke();
            }
            if (coin < 0) continue;
            const x = xFor(coin, y);
            ctx.fillStyle = '#fdd25f'; ctx.strokeStyle = '#885927'; ctx.lineWidth = 2;
            ctx.beginPath(); ctx.ellipse(x, y, size * .64, size * .46, 0, 0, Math.PI * 2);
            ctx.fill(); ctx.stroke();
            ctx.fillStyle = '#fff1a8'; ctx.fillRect(x - 2, y - size / 4, 4, size / 2);
        }
        const x = xFor(nextLane, 342);
        ctx.fillStyle = '#c2fae437';
        ctx.beginPath(); ctx.ellipse(x, 386, 38, 10, 0, 0, Math.PI * 2); ctx.fill();
        if (shield && phase === 'playing') {
            ctx.strokeStyle = '#7ce9ff'; ctx.lineWidth = 4;
            ctx.beginPath(); ctx.arc(x, 340, 49, 0, Math.PI * 2); ctx.stroke();
        }
        if (sprite.complete && sprite.naturalWidth > 0) ctx.drawImage(sprite, x - 46, 291, 92, 92);
        else {
            ctx.fillStyle = '#6ee7c0';
            ctx.fillRect(x - 25, 315, 50, 50);
        }
    }

    function ui() {
        launch.disabled = phase !== 'idle';
        select.disabled = phase !== 'idle';
        for (const other of betweenRuns) {
            for (const control of other.querySelectorAll('button, input:not([type="hidden"])')) {
                control.disabled = phase !== 'idle';
            }
        }
        moves.forEach((button) => { button.disabled = phase !== 'playing'; });
        stop.disabled = !(phase === 'retry' || (phase === 'playing' && path.length));
        stop.textContent = phase === 'retry' ? '重试结算' : '结束并结算';
    }

    async function post(url, data) {
        const response = await fetch(url, {
            method: 'POST', credentials: 'same-origin',
            headers: {'Content-Type': 'application/json', 'X-CSRFToken': form.elements.csrfmiddlewaretoken.value},
            body: JSON.stringify(data),
        });
        if (!response.headers.get('content-type')?.includes('application/json')) {
            throw new Error('会话可能已过期，请刷新页面后重新登录。');
        }
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || '请求失败。');
        return result;
    }

    function updateLeaderboard(leaders) {
        if (!leaders?.length) return;
        const tbody = root.querySelector('[data-leaders]');
        tbody.replaceChildren(...leaders.map(({name, score: best, mine}, i) => {
            const row = document.createElement('tr');
            for (const value of [i + 1, mine ? `${name}（你）` : name, best]) {
                row.insertCell().textContent = value;
            }
            return row;
        }));
    }

    async function finish() {
        if (phase !== 'playing' && phase !== 'retry') return;
        cancelAnimationFrame(frame);
        phase = 'settling';
        status.textContent = '正在由服务器结算……';
        ui(); draw(0);
        try {
            const result = await post(root.dataset.settle, {run_id: game.run_id, path});
            root.querySelector('[data-wallet]').textContent = result.coins;
            root.querySelector('[data-best]').textContent = result.best;
            root.querySelector('[data-score]').textContent = result.score;
            root.querySelector('[data-earned]').textContent = result.earned;
            updateLeaderboard(result.leaders);
            status.textContent = `本局 ${result.score} 分，${result.earned} 枚金币已入库。个人最佳 ${result.best} 分。`;
            phase = 'idle';
        } catch (error) {
            status.textContent = `未能确认结算：${error.message}可以重试，不会重复发金币。`;
            phase = 'retry';
        }
        ui();
    }

    function step(now) {
        if (phase !== 'playing') return;
        const progress = Math.max(0, Math.min(1, (now - started) / game.tick_ms));
        if (progress >= 1) {
            const index = path.length;
            const [coin, block] = game.rows[index];
            lane = nextLane;
            path.push(lane);
            if (lane === block) {
                if (!shield) { finish(); return; }
                shield = false;
            }
            const picked = coin >= 0 && (lane === coin || (game.equipped === 'magnet' && index < game.magnet_ticks));
            earned += Number(picked);
            score += picked ? 15 : 10;
            root.querySelector('[data-score]').textContent = score;
            root.querySelector('[data-earned]').textContent = earned;
            if (path.length === game.rows.length) { finish(); return; }
            started = now;
            ui();
        }
        draw(progress >= 1 || reducedMotion.matches ? 0 : progress);
        frame = requestAnimationFrame(step);
    }

    for (const other of betweenRuns) {
        other.addEventListener('submit', (event) => { if (phase !== 'idle') event.preventDefault(); });
    }

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (phase !== 'idle') return;
        const option = select.selectedOptions[0];
        phase = 'loading'; ui();
        status.textContent = '正在准备赛道……';
        try {
            game = await post(root.dataset.start, {item: option.value});
            if (option.value) {
                const count = Number(option.dataset.count) - 1;
                option.dataset.count = count;
                option.textContent = `${option.value === 'shield' ? '护盾' : '磁铁'}（${count}）`;
                if (count === 0) { option.disabled = true; select.value = ''; }
            }
            path = [];
            lane = nextLane = 1;
            score = earned = 0;
            root.querySelector('[data-score]').textContent = '0';
            root.querySelector('[data-earned]').textContent = '0';
            shield = game.equipped === 'shield';
            status.textContent = '避开红色路障，收集金色金币；可以随时结束并结算。';
            started = performance.now();
            phase = 'playing';
            frame = requestAnimationFrame(step);
        } catch (error) {
            status.textContent = error.message;
            phase = 'idle';
        }
        ui();
    });

    function move(delta) {
        if (phase === 'playing') {
            nextLane = Math.max(0, Math.min(2, lane + delta));
        }
    }
    moves.forEach((button) => button.addEventListener('click', () => move(Number(button.dataset.move))));
    stop.addEventListener('click', finish);
    document.addEventListener('keydown', (event) => {
        if (phase !== 'playing' || event.target.closest('input,textarea,select,[contenteditable]') || event.altKey || event.ctrlKey || event.metaKey) return;
        const delta = {ArrowLeft: -1, ArrowRight: 1, a: -1, d: 1}[event.key];
        if (delta) { event.preventDefault(); move(delta); }
    });
    draw(0); ui();
})();
