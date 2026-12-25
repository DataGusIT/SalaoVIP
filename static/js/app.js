// Comportamentos compartilhados. Tudo é ligado por atributos data-*.
const $$ = (seletor, raiz = document) => [...raiz.querySelectorAll(seletor)];

// --- Avisos ---
$$(".toast").forEach((toast) => {
  const fechar = () => toast.remove();
  toast.querySelector("button").addEventListener("click", fechar);
  // Erros ficam até a pessoa fechar.
  if (!toast.classList.contains("error")) setTimeout(fechar, 7000);
});

// --- Menu lateral no celular ---
const lateral = document.querySelector(".lateral");
const botaoMenu = document.querySelector("[data-menu]");
if (lateral && botaoMenu) {
  const alternar = (abrir) => {
    lateral.classList.toggle("aberta", abrir);
    botaoMenu.setAttribute("aria-expanded", abrir);
    if (abrir) lateral.querySelector("nav a").focus();
  };
  botaoMenu.addEventListener("click", (e) => { e.stopPropagation(); alternar(true); });
  document.addEventListener("click", (e) => { if (!lateral.contains(e.target)) alternar(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && lateral.classList.contains("aberta")) { alternar(false); botaoMenu.focus(); }
  });
}

// --- Eventos delegados: valem também para o conteúdo carregado na gaveta ---
document.addEventListener("click", (e) => {
  const senha = e.target.closest("[data-ver-senha]");
  if (senha) {
    const campo = senha.parentElement.querySelector("input");
    const mostrar = campo.type === "password";
    campo.type = mostrar ? "text" : "password";
    senha.setAttribute("aria-pressed", mostrar);
  }
  const copiar = e.target.closest("[data-copiar]");
  if (copiar) {
    navigator.clipboard.writeText(copiar.dataset.copiar).then(() => { copiar.lastChild.textContent = " Copiado"; });
  }
  const fechar = e.target.closest("[data-fechar]");
  if (fechar) fechar.closest("dialog").close();
});

document.addEventListener("input", (e) => {
  if (!e.target.matches("[data-telefone]")) return;
  const campo = e.target;
  if (campo.selectionStart !== campo.value.length) return; // não atrapalha a edição no meio
  const d = campo.value.replace(/\D/g, "").slice(0, 11);
  const corte = d.length > 10 ? 7 : 6;
  if (e.inputType?.startsWith("delete")) return;
  campo.value = d.length < 3 ? d : `(${d.slice(0, 2)}) ${d.slice(2, corte)}${d.length > corte ? "-" + d.slice(corte) : ""}`;
});

document.addEventListener("change", (e) => {
  if (e.target.matches("[data-enviar]")) e.target.form.requestSubmit();
  if (e.target.matches("input[type=file]")) {
    const previa = e.target.form.querySelector("[data-previa]");
    const arquivo = e.target.files[0];
    if (previa && arquivo) { previa.src = URL.createObjectURL(arquivo); previa.hidden = false; }
  }
});

// --- Confirmação antes de ações difíceis de desfazer; e trava de envio duplo ---
const confirmar = document.getElementById("confirmar");
document.addEventListener("submit", (e) => {
  const form = e.target;
  if (form.dataset.confirmar && !form.dataset.confirmado) {
    e.preventDefault();
    confirmar.querySelector("p").textContent = form.dataset.confirmar;
    const sim = confirmar.querySelector("[data-sim]");
    sim.textContent = form.dataset.botao || "Confirmar";
    sim.onclick = () => { form.dataset.confirmado = "1"; confirmar.close(); form.requestSubmit(); };
    confirmar.showModal();
    return;
  }
  if (form.method !== "post") return;
  if (form.dataset.enviando) { e.preventDefault(); return; }
  form.dataset.enviando = "1";
});
// Ao voltar pelo histórico, a página volta com os formulários liberados.
window.addEventListener("pageshow", () => $$("form").forEach((f) => { delete f.dataset.enviando; delete f.dataset.confirmado; }));

// --- Gaveta: abre o detalhe sem sair da agenda. Sem JS, o link abre a página ---
const gaveta = document.getElementById("gaveta");
if (gaveta) {
  document.addEventListener("click", async (e) => {
    const link = e.target.closest("a[data-gaveta]");
    if (!link || e.ctrlKey || e.metaKey || e.shiftKey || matchMedia("(max-width: 40rem)").matches) return;
    e.preventDefault();
    try {
      const resposta = await fetch(link.href);
      if (!resposta.ok || resposta.redirected) throw new Error();
      const pagina = new DOMParser().parseFromString(await resposta.text(), "text/html");
      const corpo = gaveta.querySelector(".gaveta-corpo");
      corpo.replaceChildren(...pagina.querySelector("[data-conteudo-gaveta]").childNodes);
      $$("form[method=post]", corpo).forEach((form) => {
        const voltar = Object.assign(document.createElement("input"), { type: "hidden", name: "next", value: location.pathname + location.search });
        if (!form.getAttribute("action")) form.action = link.href;
        form.append(voltar);
      });
      gaveta.showModal();
      corpo.scrollTop = 0;
    } catch {
      location.href = link.href;
    }
  });
}
$$("dialog").forEach((d) => d.addEventListener("click", (e) => { if (e.target === d) d.close(); }));

// --- Agenda: tocar num espaço vazio abre o encaixe já preenchido ---
$$(".coluna").forEach((coluna) => {
  coluna.addEventListener("click", (e) => {
    if (e.target.closest(".bloco, .bloqueado")) return;
    const minutos = (e.clientY - coluna.getBoundingClientRect().top) / Number(coluna.dataset.px);
    const total = Number(coluna.dataset.inicio) * 60 + Math.floor(minutos / 15) * 15;
    const hora = `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
    location.href = `${coluna.dataset.url}&hora=${hora}`;
  });
});
const grade = document.querySelector(".grade");
const agora = document.querySelector(".agora");
if (grade && agora) grade.scrollTop = Math.max(0, agora.offsetTop - grade.clientHeight / 3);

// --- Gráfico: dica ao passar o mouse, tocar ou focar ---
$$(".grafico").forEach((grafico) => {
  const dica = grafico.querySelector(".dica");
  const esconder = () => { dica.hidden = true; };
  $$("g[data-dica]", grafico).forEach((g) => {
    const mostrar = () => {
      const [valor, quando] = g.dataset.dica.split("|");
      dica.replaceChildren(Object.assign(document.createElement("b"), { textContent: valor }), quando);
      dica.hidden = false;
      const caixa = grafico.getBoundingClientRect();
      const alvo = (g.querySelector(".barra") || g).getBoundingClientRect();
      const meia = dica.offsetWidth / 2;
      const x = alvo.left + alvo.width / 2 - caixa.left;
      dica.style.left = `${Math.min(caixa.width - meia, Math.max(meia, x))}px`;
      dica.style.top = `${alvo.top - caixa.top - 8}px`;
    };
    g.addEventListener("pointerenter", mostrar);
    g.addEventListener("focus", mostrar);
    g.addEventListener("pointerleave", esconder);
    g.addEventListener("blur", esconder);
  });
});

// --- Galeria de fotos ---
const galeria = document.getElementById("galeria");
if (galeria) {
  const fotos = $$("[data-foto]");
  const img = galeria.querySelector("img");
  let atual = 0;
  const mostrar = (i) => {
    atual = (i + fotos.length) % fotos.length;
    img.src = fotos[atual].dataset.foto;
    img.alt = fotos[atual].querySelector("img").alt;
    galeria.querySelector("[data-posicao]").textContent = `${atual + 1} de ${fotos.length}`;
  };
  fotos.forEach((f, i) => f.addEventListener("click", () => { mostrar(i); galeria.showModal(); }));
  $$("[data-passo]", galeria).forEach((b) => b.addEventListener("click", () => mostrar(atual + Number(b.dataset.passo))));
  galeria.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") mostrar(atual - 1);
    if (e.key === "ArrowRight") mostrar(atual + 1);
  });
}

// --- Busca de cliente no encaixe ---
const busca = document.querySelector("[data-busca-cliente]");
if (busca) {
  const entrada = busca.querySelector("input[type=search]");
  const lista = busca.querySelector(".sugestoes");
  const id = document.getElementById("id_cliente");
  const escolhido = document.querySelector("[data-cliente-escolhido]");
  const novo = document.querySelector("[data-cliente-novo]");
  const definir = (cliente) => {
    id.value = cliente ? cliente.id : "";
    escolhido.hidden = !cliente;
    busca.hidden = novo.hidden = Boolean(cliente);
    lista.hidden = true;
    if (cliente) escolhido.querySelector("strong").textContent = cliente.nome;
    else entrada.focus();
  };
  escolhido.querySelector("button").addEventListener("click", () => definir(null));
  let espera, pedido = 0;
  entrada.addEventListener("input", () => {
    clearTimeout(espera);
    const termo = entrada.value.trim();
    if (termo.length < 2) { pedido++; lista.hidden = true; return; }
    espera = setTimeout(async () => {
      const n = ++pedido;
      const resposta = await fetch(`${busca.dataset.buscaCliente}?q=${encodeURIComponent(termo)}`);
      if (!resposta.ok || n !== pedido) return;
      const { clientes } = await resposta.json();
      if (n !== pedido) return;
      lista.replaceChildren(...clientes.map((c) => {
        const b = Object.assign(document.createElement("button"), { type: "button" });
        b.append(Object.assign(document.createElement("strong"), { textContent: c.nome }), Object.assign(document.createElement("span"), { textContent: c.telefone, className: "suave" }));
        b.addEventListener("click", () => definir(c));
        return b;
      }));
      if (!clientes.length) lista.append(Object.assign(document.createElement("p"), { textContent: "Ninguém com esse nome ou telefone. Cadastre abaixo." }));
      lista.hidden = false;
    }, 200);
  });
}
