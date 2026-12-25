// Seletor de dia e hora, usado para reservar e para remarcar.
const semana = new Intl.DateTimeFormat("pt-BR", { weekday: "short", timeZone: "UTC" });
const mes = new Intl.DateTimeFormat("pt-BR", { month: "short", timeZone: "UTC" });
const longo = new Intl.DateTimeFormat("pt-BR", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
const limpo = (texto) => texto.replace(".", "");
const el = (tag, props = {}, ...filhos) => { const e = Object.assign(document.createElement(tag), props); e.append(...filhos); return e; };

export function seletor(raiz, { url, aoEscolher }) {
  let pedido = 0;

  function mostrarHoras(area, dia, botaoDia, escolha) {
    raiz.querySelectorAll(".dia").forEach((d) => d.setAttribute("aria-pressed", d === botaoDia));
    const turnos = [["Manhã", 0, 12], ["Tarde", 12, 18], ["Noite", 18, 24]];
    area.replaceChildren(...turnos.flatMap(([nome, de, ate]) => {
      const horas = dia.horarios.filter((h) => { const n = Number(h.slice(0, 2)); return n >= de && n < ate; });
      if (!horas.length) return [];
      const botoes = horas.map((h) => {
        const b = el("button", { type: "button", className: "hora", textContent: h });
        b.setAttribute("aria-pressed", h === escolha);
        b.addEventListener("click", () => {
          area.querySelectorAll(".hora").forEach((x) => x.setAttribute("aria-pressed", x === b));
          aoEscolher(`${dia.data}T${h}`, `${longo.format(new Date(dia.data))}, ${h}`);
        });
        return b;
      });
      return [el("div", { className: "turno" }, el("h3", { textContent: nome }), el("div", { className: "horas" }, ...botoes))];
    }));
  }

  async function carregar(servico, { inicial = "", remarcar = "" } = {}) {
    const n = ++pedido;
    aoEscolher("", "");
    raiz.setAttribute("aria-busy", "true");
    raiz.replaceChildren(el("p", { className: "suave", textContent: "Buscando horários livres..." }));
    const faixa = el("div", { className: "dias" });
    const area = el("div");
    let selecionou = false;

    const pagina = async (aPartir) => {
      const q = new URLSearchParams({ servico, remarcar, a_partir: aPartir });
      const resposta = await fetch(`${url}?${q}`);
      const dados = await resposta.json();
      if (!resposta.ok) throw new Error(dados.erro);
      if (n !== pedido) return null;
      const [diaInicial, horaInicial] = inicial.split("T");
      for (const dia of dados.dias) {
        const data = new Date(dia.data);
        const vagas = dia.horarios.length;
        const b = el("button", { type: "button", className: "dia", disabled: !vagas },
          el("span", { textContent: limpo(semana.format(data)) }), el("b", { textContent: data.getUTCDate() }),
          el("span", { textContent: limpo(mes.format(data)) }), el("span", { textContent: vagas ? `${vagas} ${vagas > 1 ? "vagas" : "vaga"}` : "sem vaga" }));
        b.setAttribute("aria-pressed", "false");
        b.addEventListener("click", () => { aoEscolher("", ""); mostrarHoras(area, dia, b); });
        faixa.append(b);
        const querEste = diaInicial ? dia.data === diaInicial : true;
        if (!selecionou && vagas && querEste) {
          selecionou = true;
          const hora = dia.horarios.includes(horaInicial) ? horaInicial : null;
          mostrarHoras(area, dia, b, hora);
          if (hora) aoEscolher(`${dia.data}T${hora}`, `${longo.format(data)}, ${hora}`);
        }
      }
      if (dados.proxima) {
        const mais = el("button", { type: "button", className: "dia" }, el("b", { textContent: "+" }), el("span", { textContent: "Mais datas" }));
        mais.addEventListener("click", async () => {
          mais.disabled = true;
          try { await pagina(dados.proxima); mais.remove(); } catch { mais.disabled = false; }
        });
        faixa.append(mais);
      }
      return dados;
    };

    try {
      if (!(await pagina(""))) return;
      if (!selecionou) { inicial = ""; const livre = faixa.querySelector(".dia:not(:disabled)"); if (livre && livre.textContent.includes("vaga")) livre.click(); }
      raiz.replaceChildren(faixa, area);
      if (!area.childNodes.length) area.append(el("p", { className: "suave", textContent: "Nenhum horário livre nestas datas. Veja mais datas ou escolha outro profissional." }));
      faixa.querySelector("[aria-pressed=true]")?.scrollIntoView({ block: "nearest", inline: "center" });
    } catch (erro) {
      if (n !== pedido) return;
      const tentar = el("button", { type: "button", className: "botao leve", textContent: "Tentar de novo" });
      tentar.addEventListener("click", () => carregar(servico, { inicial, remarcar }));
      raiz.replaceChildren(el("div", { className: "pilha" }, el("p", { className: "erro-campo", textContent: erro.message || "Não consegui buscar os horários." }), tentar));
    } finally {
      if (n === pedido) raiz.removeAttribute("aria-busy");
    }
  }
  return { carregar };
}

const form = document.getElementById("assistente");
if (form) {
  const inicio = form.elements.inicio;
  const enviar = form.querySelector("[data-enviar-reserva]");
  const resumo = (nome, texto) => { const alvo = form.querySelector(`[data-resumo=${nome}]`); if (alvo) alvo.textContent = texto || "A escolher"; };
  const horas = seletor(form.querySelector("[data-seletor]"), {
    url: form.dataset.horarios,
    aoEscolher(valor, texto) { inicio.value = valor; enviar.disabled = !valor; resumo("quando", texto); },
  });

  if (form.dataset.remarcar) {
    horas.carregar(form.dataset.servico, { remarcar: form.dataset.remarcar });
  } else {
    const etapas = { servico: form.querySelector("#etapa-servico"), hora: form.querySelector("#etapa-hora") };
    const opcoes = [...form.querySelectorAll("input[name=servico]")];
    let inicial = inicio.dataset.inicial;
    const irPara = (e) => e.scrollIntoView({ block: "start" });

    const escolherServico = (radio, rolar) => {
      resumo("servico", radio.dataset.nome);
      resumo("total", radio.dataset.preco);
      etapas.hora.hidden = false;
      horas.carregar(radio.value, { inicial });
      inicial = "";
      if (rolar) irPara(etapas.hora);
    };
    const escolherProf = (radio, rolar) => {
      resumo("prof", radio.dataset.nome);
      etapas.servico.hidden = false;
      opcoes.forEach((o) => { o.closest(".escolha").hidden = o.dataset.prof !== radio.value; if (o.dataset.prof !== radio.value) o.checked = false; });
      const marcado = opcoes.find((o) => o.checked);
      if (marcado) return;
      etapas.hora.hidden = true; enviar.disabled = true; inicio.value = "";
      ["servico", "total", "quando"].forEach((r) => resumo(r, ""));
      if (rolar) irPara(etapas.servico);
    };
    form.addEventListener("change", (e) => {
      if (e.target.name === "prof") escolherProf(e.target, true);
      if (e.target.name === "servico") escolherServico(e.target, true);
    });
    const prof = form.querySelector("input[name=prof]:checked");
    const servico = form.querySelector("input[name=servico]:checked");
    if (prof) escolherProf(prof, !servico && location.search.includes("prof="));
    if (servico) escolherServico(servico, true);
  }
}
