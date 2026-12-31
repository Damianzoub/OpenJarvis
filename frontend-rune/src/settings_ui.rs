//! The Settings row in the sidebar and the pop-up that picks the language model.

use rune::{El, TextEdit, Tx, col, el, row, text, text_input};

use crate::net::{self, LlmSettings, LocalModel};
use crate::state::State;
use crate::style::*;
use crate::view::{button, pulse_dots};

/// (backend id, button label, who receives the chats)
const PROVIDERS: [(&str, &str, &str); 9] = [
    ("openai", "ChatGPT", "OpenAI"),
    ("anthropic", "Claude", "Anthropic"),
    ("gemini", "Gemini", "Google"),
    ("groq", "Groq", "Groq"),
    ("mistral", "Mistral", "Mistral"),
    ("kimi", "Kimi", "Moonshot AI"),
    ("qwen", "Qwen", "Alibaba Cloud"),
    ("openrouter", "OpenRouter", "OpenRouter"),
    ("custom", "Custom", "the server above"),
];

pub struct Settings {
    pub open: bool,
    current: Option<LlmSettings>,
    failed: bool,
    cloud: bool,
    local: Option<String>,
    provider: &'static str,
    model: TextEdit,
    url: TextEdit,
    key: TextEdit,
    saving: bool,
    msg: Option<(String, bool)>,
}

impl Default for Settings {
    fn default() -> Self {
        Settings {
            open: false,
            current: None,
            failed: false,
            cloud: false,
            local: None,
            provider: "openai",
            model: TextEdit::new(""),
            url: TextEdit::new(""),
            key: TextEdit::new("").secure(),
            saving: false,
            msg: None,
        }
    }
}

pub fn loaded(s: &mut State, settings: Option<LlmSettings>) {
    let st = &mut s.settings;
    st.failed = settings.is_none();
    let Some(new) = settings else { return };
    let saved = new.provider.as_deref();
    st.cloud = saved.is_some_and(|p| p != "ollama");
    if st.cloud {
        st.provider = PROVIDERS.iter().find(|p| Some(p.0) == saved).map_or("openai", |p| p.0);
        st.model = TextEdit::new(new.model.clone().unwrap_or_default());
        st.url = TextEdit::new(new.base_url.clone().unwrap_or_default());
    } else {
        st.local = new.model.clone();
    }
    st.current = Some(new);
}

pub fn saved(s: &mut State, result: Result<(), String>) {
    s.settings.saving = false;
    s.settings.msg = Some(match result {
        Ok(()) => {
            s.settings.key = TextEdit::new("").secure();
            refresh(s);
            ("Saved. Your next message uses this model.".into(), false)
        }
        Err(why) => (format!("Not saved. {why}"), true),
    });
}

fn refresh(s: &State) {
    let Some(wake) = s.waker.clone() else { return };
    let (tx, inflight) = (s.tx.clone(), s.inflight.clone());
    std::thread::spawn(move || net::fetch_llm_settings(&tx, &wake, &inflight));
}

fn open(s: &mut State) {
    s.settings.open = true;
    s.settings.msg = None;
    refresh(s);
}

pub fn close(s: &mut State) {
    s.settings.open = false;
    s.settings.key = TextEdit::new("").secure();
}

fn has_key(st: &Settings) -> bool {
    let Some(c) = &st.current else { return false };
    // A custom key was saved for one URL, so it only counts while that URL is unchanged.
    c.saved_keys.iter().any(|k| k == st.provider)
        && (st.provider != "custom" || c.base_url.as_deref() == Some(st.url.text.trim()))
}

/// What to send, or what is still missing.
fn request(st: &Settings) -> Result<serde_json::Value, &'static str> {
    if !st.cloud {
        let model = st.local.as_ref().ok_or("Pick a model first")?;
        return Ok(serde_json::json!({"provider": "ollama", "model": model}));
    }
    let (model, url, key) = (st.model.text.trim(), st.url.text.trim(), st.key.text.trim());
    if model.is_empty() {
        return Err("Type the model's name");
    }
    let custom = st.provider == "custom";
    if custom && !(url.starts_with("http://") || url.starts_with("https://")) {
        return Err("The URL has to start with http:// or https://");
    }
    if key.is_empty() && !custom && !has_key(st) {
        return Err("Paste your API key");
    }
    let mut body = serde_json::json!({"provider": st.provider, "model": model});
    if custom {
        body["base_url"] = url.into();
    }
    if !key.is_empty() {
        body["api_key"] = key.into();
    }
    Ok(body)
}

fn save(s: &mut State) {
    if s.settings.saving {
        return;
    }
    let Some(wake) = s.waker.clone() else { return };
    match request(&s.settings) {
        Ok(body) => {
            s.settings.saving = true;
            s.settings.msg = None;
            net::save_llm(body, s.tx.clone(), wake, s.inflight.clone());
        }
        Err(missing) => s.settings.msg = Some((missing.into(), true)),
    }
}

pub fn sidebar_section(s: &State) -> El {
    let model = s.settings.current.as_ref().map_or("...", |c| c.model.as_deref().unwrap_or("Default model"));
    col().key("sidebar-settings").role("button").label("Settings").focusable(true)
        .w_full().gap(4.0).py(10.0).px(6.0)
        .border_sides([1.0, 0.0, 0.0, 0.0], border())
        .hover(cyan_tint("0a")).hover_group().press_scale(0.98).cursor(rune::Cursor::Pointer)
        .help("Choose the language model")
        .child(text("SETTINGS").font(mono(10.0, 500.0, 2.0)).color(cyan_dim_text()).group_color(cyan()))
        .child(text(model.to_string()).font(mono(9.0, 400.0, 0.5)).color(cyan_dim_text()).max_lines(1))
        .on_press(open)
}

fn note(t: impl Into<String>) -> El {
    text(t.into()).font(mono(9.5, 400.0, 0.0)).color(cyan_dim_text()).wrap().w_full()
}

fn tab(key: &str, label: &str, on: bool, cloud: bool) -> El {
    row().key(key.to_string()).role("tab").label(label.to_string()).focusable(true).checked(on)
        .grow(1.0).h(32.0).center_y().justify_center()
        .border(1.0, if on { cyan() } else { border() }).fill(if on { cyan_tint("22") } else { rune::Color::TRANSPARENT })
        .hover(cyan_tint("15")).cursor(rune::Cursor::Pointer)
        .child(text(label.to_string()).font(mono(10.0, 500.0, 1.5)).color(if on { cyan() } else { cyan_dim_text() }))
        .on_press(move |s: &mut State| {
            s.settings.cloud = cloud;
            s.settings.msg = None;
        })
}

fn local_row(m: &LocalModel, on: bool) -> El {
    let dot = el().size(8.0, 8.0).radius(4.0).border(1.0, if on { cyan() } else { cyan_dim_text() })
        .fill(if on { cyan() } else { rune::Color::TRANSPARENT });
    let tag = if !m.tools { "can't use tools" } else if m.online { "runs online" } else { "" };
    let r = row().key(format!("local-{}", m.name)).role("radio").label(format!("{} {tag}", m.name)).checked(on)
        .w_full().h(32.0).px(8.0).gap(10.0).center_y()
        .border_sides([0.0, 0.0, 1.0, 0.0], cyan_tint("10")).fill(if on { cyan_tint("14") } else { rune::Color::TRANSPARENT })
        .child(dot)
        .child(text(m.name.clone()).font(mono(11.0, 400.0, 0.0)).color(if on { cyan() } else { bright() }).max_lines(1).grow(1.0).min_w(0.0))
        .child(text(tag).font(mono(9.0, 400.0, 0.0)).color(cyan_dim_text()));
    if !m.tools {
        return r.opacity(0.5);
    }
    let name = m.name.clone();
    r.focusable(true).hover(cyan_tint("0a")).cursor(rune::Cursor::Pointer).on_press(move |s: &mut State| {
        s.settings.local = Some(name.clone());
        s.settings.msg = None;
    })
}

fn local_tab(st: &Settings) -> El {
    let Some(c) = &st.current else {
        return note(if st.failed { "Can't reach the backend, so your models can't be listed." } else { "Looking for your models..." });
    };
    if !c.ollama_running {
        return note("Ollama isn't running. Start it, then open Settings again.");
    }
    if c.local_models.is_empty() {
        return note("No models installed yet. Try: ollama pull qwen2.5:7b");
    }
    let mut list = col().key("local-models").role("radiogroup").label("Models on this Mac").w_full();
    for m in &c.local_models {
        list = list.child(local_row(m, st.local.as_deref() == Some(&m.name)));
    }
    col().key("local-scroll").w_full().max_h(200.0).child(list).scroll(rune::ScrollSpec { stick_bottom: false })
}

fn field(key: &str, label: &str, edit: &TextEdit, hint: &str, get: fn(&mut State) -> &mut TextEdit) -> El {
    row().key(format!("{key}-row")).w_full().gap(10.0).center_y()
        .child(text(label.to_string()).font(mono(10.0, 400.0, 0.0)).color(cyan_dim_text()).w(48.0))
        .child(text_input(edit, mono(11.0, 400.0, 0.0)).key(key.to_string()).label(label.to_string())
            .single_line().placeholder(hint.to_string(), cyan_dim_text())
            .color(bright()).grow(1.0).min_w(0.0).px(8.0).py(6.0)
            .border(1.0, if edit.focused { cyan() } else { border() })
            .on_edit(get)
            .on_submit(|s: &mut State, _: &mut Tx| save(s)))
}

fn cloud_tab(st: &Settings) -> El {
    let mut chips = row().key("providers").role("radiogroup").label("Provider").w_full().gap(6.0).flex_wrap();
    for (id, label, _) in PROVIDERS {
        let on = st.provider == id;
        chips = chips.child(row().key(format!("provider-{id}")).role("radio").label(label).focusable(true).checked(on)
            .h(28.0).px(10.0).center_y().border(1.0, if on { cyan() } else { border() })
            .fill(if on { cyan_tint("22") } else { rune::Color::TRANSPARENT })
            .hover(cyan_tint("15")).cursor(rune::Cursor::Pointer)
            .child(text(label).font(mono(10.0, 400.0, 0.0)).color(if on { cyan() } else { cyan_dim_text() }))
            .on_press(move |s: &mut State| {
                if s.settings.provider != id {
                    s.settings.provider = id;
                    // A key or model typed for one provider must not go to another.
                    s.settings.key = TextEdit::new("").secure();
                    s.settings.model = TextEdit::new("");
                }
                s.settings.msg = None;
            }));
    }
    let model_hint = if st.provider == "openai" { "e.g. gpt-6-luna" } else { "Name from the provider's docs" };
    let key_hint = if has_key(st) { "Saved. Leave empty to keep it" } else if st.provider == "custom" { "Only if the server needs one" } else { "Paste your key" };
    let mut form = col().key("cloud-form").w_full().gap(8.0).child(chips).child(el().h(4.0));
    if st.provider == "custom" {
        form = form.child(field("llm-url", "URL", &st.url, "https://.../v1", |s| &mut s.settings.url));
    }
    form.child(field("llm-model", "Model", &st.model, model_hint, |s| &mut s.settings.model))
        .child(field("llm-key", "Key", &st.key, key_hint, |s| &mut s.settings.key))
        .child(note("Keys are kept in your macOS Keychain."))
}

fn destination(st: &Settings) -> String {
    if st.cloud {
        let who = PROVIDERS.iter().find(|p| p.0 == st.provider).map_or("", |p| p.2);
        return format!("Your chats will be sent to {who}.");
    }
    let picked = st.current.iter().flat_map(|c| &c.local_models).find(|m| Some(&m.name) == st.local.as_ref());
    match picked {
        Some(m) if m.online => "This model runs on Ollama's servers, so your chats will be sent there.".into(),
        Some(_) => "The model runs on this Mac.".into(),
        None => "Pick a model.".into(),
    }
}

pub fn dialog(s: &State) -> El {
    let st = &s.settings;
    let x = text("✕").key("settings-x").role("button").label("Close").focusable(true)
        .font(mono(12.0, 400.0, 0.0)).color(cyan_dim_text()).px(6.0).hover(cyan_tint("15")).cursor(rune::Cursor::Pointer)
        .on_press(close);
    let status = if st.saving {
        row().key("settings-msg").gap(8.0).center_y().child(pulse_dots(cyan())).child(note("Testing the model..."))
    } else if let Some((m, err)) = &st.msg {
        text(m.clone()).key("settings-msg").role("status").font(mono(9.5, 400.0, 0.0))
            .color(if *err { red() } else { cyan() }).wrap().w_full()
    } else {
        el().key("settings-msg")
    };
    let save_btn = button("settings-save", "TEST & SAVE", true, cyan()).on_press(save);
    let save_btn = if st.saving { save_btn.opacity(0.5) } else { save_btn };
    let dialog = col().key("settings-dialog").role("dialog").label("Settings").w(460.0).gap(12.0).padding(20.0)
        .fill(surface()).border(1.0, cyan()).shadow(0.0, 40.0, cyan_tint("33"))
        .transition(rune::Transition::scale(0.96).combined(rune::Transition::opacity()))
        .child(row().w_full().center_y()
            .child(text("SETTINGS").font(mono(12.0, 500.0, 3.0)).color(cyan()))
            .child(el().grow(1.0)).child(x))
        .child(text("LANGUAGE MODEL").font(mono(10.0, 500.0, 2.0)).color(cyan_dim_text()))
        .child(row().role("tablist").w_full().gap(8.0)
            .child(tab("tab-local", "ON THIS MAC", !st.cloud, false))
            .child(tab("tab-key", "API KEY", st.cloud, true)))
        .child(if st.cloud { cloud_tab(st) } else { local_tab(st) })
        .child(col().w_full().gap(4.0).pt(10.0).border_sides([1.0, 0.0, 0.0, 0.0], border())
            .child(text(destination(st)).key("destination").font(mono(10.0, 400.0, 0.0)).color(bright()).wrap().w_full())
            .child(note("Voice and note search keep their own models.")))
        .child(status)
        .child(row().w_full().justify_end().child(save_btn))
        .modal(true, close);
    el().key("settings-scrim").pin(Some(0.0), Some(0.0), Some(0.0), Some(0.0)).fill(rune::Color::BLACK.alpha(0.6))
        .transition(rune::Transition::opacity())
        .center().child(dialog)
}

pub fn scene_local(s: &mut State) {
    let m = |name: &str, tools, online| LocalModel { name: name.into(), tools, online };
    s.settings.open = true;
    s.settings.local = Some("qwen2.5:7b".into());
    s.settings.current = Some(LlmSettings {
        model: Some("qwen2.5:7b".into()),
        provider: Some("ollama".into()),
        ollama_running: true,
        local_models: vec![m("qwen2.5:7b", true, false), m("mistral:latest", true, false), m("gemma2:2b", false, false), m("deepseek-v4.1-flash:cloud", true, true)],
        ..Default::default()
    });
}

pub fn scene_key(s: &mut State) {
    scene_local(s);
    s.settings.cloud = true;
    s.settings.model = TextEdit::new("gpt-6-luna");
    s.settings.key = TextEdit::new("sk-example-key").secure();
}

pub fn scene_custom(s: &mut State) {
    scene_key(s);
    s.settings.provider = "custom";
    s.settings.url = TextEdit::new("http://localhost:1234/v1");
    s.settings.msg = Some(("Not saved. The provider didn't accept this API key".into(), true));
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cloud(provider: &'static str, model: &str, key: &str) -> Settings {
        Settings { cloud: true, provider, model: TextEdit::new(model), key: TextEdit::new(key).secure(), ..Default::default() }
    }

    #[test]
    fn asks_for_what_is_missing() {
        assert_eq!(request(&Settings::default()), Err("Pick a model first"));
        assert_eq!(request(&cloud("openai", "", "k")), Err("Type the model's name"));
        assert_eq!(request(&cloud("openai", "m", "")), Err("Paste your API key"));
        assert!(request(&cloud("custom", "m", "")).is_err());
    }

    #[test]
    fn a_saved_key_is_enough_but_a_custom_one_only_for_its_url() {
        let saved = |p: &str| Some(LlmSettings { base_url: Some("https://a/v1".into()), saved_keys: vec![p.into()], ..Default::default() });
        let mut st = cloud("kimi", "m", "");
        st.current = saved("kimi");
        assert_eq!(request(&st), Ok(serde_json::json!({"provider": "kimi", "model": "m"})));
        let mut st = cloud("custom", "m", "");
        st.current = saved("custom");
        st.url = TextEdit::new("https://b/v1");
        assert!(!has_key(&st));
        st.url = TextEdit::new("https://a/v1");
        assert!(has_key(&st));
    }
}
