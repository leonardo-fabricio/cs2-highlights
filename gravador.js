// Roda dentro do CS2, carregado pelo HLAE. gravar.py define CONFIG no lugar do marcador.
{
	const CONFIG = /*CONFIG*/ null;
	const ID = 'cs2-highlights-gravador';
	const FOLGA = 192; // ticks tocados antes de cada trecho, para a câmera estabilizar

	let estado = 'menu';
	let desde = Date.now();
	let atual = 0;
	let ultimaTrava = 0;
	let tentativa = 1;
	let ultimoTick = 0;
	let ultimoAvanco = 0;

	const log = (texto) => mirv.message(`[highlights] ${texto}\n`);
	const mudar = (novo) => {
		estado = novo;
		desde = Date.now();
	};
	const passou = (ms) => Date.now() - desde >= ms;

	function indiceDoJogador() {
		for (let i = 1; i <= 64; i++) {
			const e = mirv.getEntityFromIndex(i);
			if (e && e.isPlayerController() && String(e.getSteamId()) === CONFIG.steamid) return i;
		}
		return null;
	}

	function travarCamera() {
		if (Date.now() - ultimaTrava < 100) return;
		ultimaTrava = Date.now();
		const i = indiceDoJogador();
		if (i !== null) mirv.exec(`spec_player ${i}`);
	}

	function falhar(motivo) {
		log(`ERRO ${motivo}`);
		mudar('saindo');
	}

	// O menu de pausa (Esc) para a demo, mas a gravação continuaria com a imagem congelada.
	function demoTravou() {
		const tick = mirv.getDemoTick();
		if (tick !== ultimoTick) {
			ultimoTick = tick;
			ultimoAvanco = Date.now();
		}
		return Date.now() - ultimoAvanco > 1500;
	}

	function irParaTrecho() {
		mirv.exec('gameui_hide');
		mirv.exec(`demo_gototick ${Math.max(1, CONFIG.trechos[atual][0] - FOLGA)}`);
		mudar('buscando');
	}

	const passos = {
		menu() {
			if (!passou(12000)) return;
			mirv.exec(`playdemo "${CONFIG.demo}"`);
			mudar('carregando');
		},
		carregando() {
			if (passou(120000)) return falhar('a demo nao abriu');
			if (!mirv.isPlayingDemo() || !(mirv.getDemoTick() > 0)) {
				return;
			}
			if (indiceDoJogador() === null) return;
			mudar('preparando');
		},
		preparando() {
			if (!passou(3000)) return;
			CONFIG.comandos.forEach((c) => mirv.exec(c));
			irParaTrecho();
		},
		buscando() {
			if (passou(120000)) return falhar(`nao chegou ao trecho ${atual + 1}`);
			const [inicio] = CONFIG.trechos[atual];
			const tick = mirv.getDemoTick();
			if (!passou(500) || !(tick >= inicio - FOLGA - 64 && tick < inicio)) return;
			mirv.exec('demo_resume');
			CONFIG.limpar.forEach((c) => mirv.exec(c));
			mudar('esperando');
		},
		esperando() {
			travarCamera();
			if (passou(60000)) return falhar(`demo parada antes do trecho ${atual + 1}`);
			if (mirv.getDemoTick() < CONFIG.trechos[atual][0]) return;
			const nome = `t${String(atual).padStart(3, '0')}-${tentativa}`;
			mirv.exec(`mirv_streams record name "${CONFIG.pasta}\\${nome}"`);
			mirv.exec('mirv_streams record start');
			ultimoAvanco = Date.now();
			log(`gravando ${atual + 1}/${CONFIG.trechos.length}`);
			mudar('gravando');
		},
		gravando() {
			travarCamera();
			const fim = CONFIG.trechos[atual][1];
			const travou = demoTravou();
			if (!travou && mirv.isPlayingDemo() && mirv.getDemoTick() < fim) return;
			mirv.exec('mirv_streams record end');
			if (travou) {
				log(`demo pausada, refazendo o trecho ${atual + 1}`);
				if (++tentativa > 5) return falhar('a demo pausou vezes demais');
			} else {
				atual++;
				tentativa = 1;
			}
			mudar('intervalo');
		},
		intervalo() {
			if (!passou(1500)) return;
			if (atual < CONFIG.trechos.length) return irParaTrecho();
			log('CONCLUIDO');
			mudar('saindo');
		},
		saindo() {
			if (!passou(3000)) return;
			mirv.events.clientFrameStageNotify.on(ID, () => {});
			mirv.exec('quit');
		},
	};

	mirv.events.clientFrameStageNotify.on(ID, (e) => {
		if (!e.isBefore) passos[estado]();
	});
	log('script carregado');
}
