# SuperAgent · English practice branch

[简体中文](README.md) · **English reference**

**Let AI handle the busywork. Keep your time for yourself.**

SuperAgent keeps project notes and long-term memory on your computer so you can pick up a project with a different AI assistant. The project is designed primarily for **Chinese-language workflows**. The [Chinese README](README.md) is the primary documentation. Many prompts, file names, and command responses are in Chinese.

Suppose you tell an assistant, “For slide four, show only the conclusion. I'll explain the reasoning out loud.” A useful project note keeps the slide number, the reason for the edit, and the occasion. The next assistant can continue the draft without applying that instruction to every presentation you give.

## Practice spoken English

This is the `feature/english-learning` branch. It adds a spoken English practice workflow for Chinese-speaking learners to the [main project](https://github.com/qinpai/SuperAgent/blob/main/README.en.md). Your chat client handles voice input and playback. Text also works.

Start with “Let's practice English. Keep it short.” The assistant might ask *How was lunch?* One word is enough. It learns about your available time, listening comfort, speaking habits, and goals gradually. You can skip a question, change topics, or stop.

Corrections wait until you finish. If something blocks understanding, keeps recurring, or you ask for help, the assistant picks one point at a time.

> **Learner** — Yesterday I walk to the library.
>
> **Assistant** — You said “I walk.” Try “I walked.” Say it again.
>
> *The assistant waits for you to try.*
>
> **Learner** — Yesterday I walked to the library.
>
> **Assistant** — What did you read there?

| Request | What to expect |
| --- | --- |
| “Give me a hint.” | One or two words, then time to answer. |
| “That was too long.” | A shorter sentence now. Only preferences you approve are saved. |
| “Save this phrase and stop here.” | A local note and a place to resume. Saving a word alone does not count as a lesson. |
| “Pick up where we left off.” | The assistant runs `english-resume` and checks available preferences, feedback, and the latest actual lesson before speaking. |
| “Let's review last week.” | The English keeper prepares an outline for the selected week. The assistant checks the outline against the receipt, then practices with you. |

This opening check is specific to English practice. Daily sessions do not create long-term cards. After a real weekly review, you can choose to save a single card covering that week's learning and your actual responses. A later follow-up updates the same week. You can also practice without saving.

[First session](第一次练英语.md) · [Teaching and correction](语音与聊天.md) · [Practice skill](skills/english-practice/SKILL.md) · [Weekly review](skills/english-weekly-review/SKILL.md) · [Record formats](skills/session-handoff/references/english.md)

## What changed in V2

Imagine a reading group moves from East Hall to West Hall on April 5. The assistant receives the notice on April 8. Where should you have gone on April 6? **West Hall.** What would the assistant have told you that day? **East Hall.**

The author rebuilt a personal library by revisiting notes that had already been selected and reviewed. Two open-source projects informed the work.

- [HippoRAG 2](https://github.com/OSU-NLP-Group/HippoRAG) inspired the distinction between facts, the people or things they refer to, and the original passages. Each fact keeps enough context to explain who changed what, why, and under which conditions. Shared entities can connect related cards.
- [Graphiti](https://github.com/getzep/graphiti) inspired two timelines. One tracks when a fact became true and stopped being true. The other tracks when the system recorded it and withdrew it. Unknown dates stay unknown.

The public toolkit lets you try time filters and ranking on reviewed cards. It uses a lightweight local word and character index. The author's private experiments used a Chinese embedding model and multiple facts per card. The [V2 design notes and comparison](docs/V2.md) are in Chinese.

### What remains open

You can explicitly look up a card or run a query. There is no general policy that decides when every assistant should fetch memories, which ones it should load, or how to use them in an answer. Each project has its own keeper. No single agent manages all your data. Automatically deciding what deserves lasting memory in a raw conversation remains a research question.

## Try the example offline

From a checkout, run the following command with Python 3.10 or later.

```powershell
python -B -X utf8 demo_v2.py
```

The demo uses four fictional cards in a temporary directory and cleans up on exit. It needs no personal history, model, or API key. The first two lines show the venue on April 6 (`西厅`, West Hall) and the venue on record that day (`东厅`, East Hall). Then compare `graph` with `isolated` to see what happens when two cards share a label.

## Start with an assistant

1. Create an empty working folder such as `D:\AI` on Windows. Open it in an assistant that can read files, write files, and run commands.
2. Send the following prompt. The assistant acts as the setup administrator for this installation.
3. Review which projects it found and what is missing. Confirm coverage before it seals the import. Decide separately which cards may be distilled into long-term conclusions.

> Set up the feature/english-learning branch of https://github.com/qinpai/SuperAgent in this folder. Read README.en.md and AGENTS.md first. Create an empty private workspace. Ask which clients, projects and dates you may read, what to exclude, and which tools to use. Process only the history I approve, without launching subagents. Give me a fallback prompt for missing conversations. Wait for my confirmation before sealing the import. Then enable English practice and start with one short question.

If you only want to practice, say “Start with an empty library, skip history, and leave external tools off.” Daily practice, vocabulary, and saved preferences work locally. Choose a keeper tool when you want a weekly review.

The administrator asks which tools should handle **project upkeep** and **distillation**. Distillation means turning reviewed evidence into a conclusion that retains its scope and source. You can choose a different tool for each role.

| Choice | What happens |
| --- | --- |
| Off, the default | Set up, import, fill gaps, and review cards without invoking another tool. |
| Manual handoff | Take a prepared request to a separate tool or session of your choice. The administrator checks the returned result before saving it. |
| External CLI | Supply a program and arguments that meet the [tool contract](AGENTS.md#选择执行工具). The default action previews the request. Explicit execution calls the selected tool once. |

There is no required CLI, provider, or model. A missing tool, timeout, or invalid response stops that step. The toolkit does not silently delegate to a chat client's built-in subagent. Check your chosen tool's network access, permissions, and costs.

## Which conversations can be imported?

| Local source | What the importer can read | Possible gaps |
| --- | --- | --- |
| <img src="assets/doubao.svg" width="22" alt=""> Doubao | Local Agent-mode session traces | Regular chats, cloud-only history, and attachments |
| <img src="assets/deepseek.svg" width="22" alt=""> DeepSeek Harness | Compressed v4 sessions, with the main session selected by default | Other formats and unapproved branches |
| <img src="assets/codex.svg" width="22" alt=""> Codex | Local rollout records in `sessions` | Sessions from other devices and files never downloaded |

You can import from one client and use a different tool as your project keeper. If a session is unavailable, the administrator fills in a [fallback prompt](补录模板.md) with the project ID, source ID, and destination. Send it to the original conversation. If that assistant cannot write to your computer, return its JSON to the administrator. Any gaps stay marked.

## How work moves through the system

```mermaid
flowchart TD
  A[Create an empty workspace] --> B[Choose tools and approve sources]
  B --> C[Import available history]
  B --> D[Ask the original session for missing notes]
  C --> E[Project records and source cards]
  D --> E
  E --> F[Confirm coverage and review cards]
  F --> G[Distill approved evidence and build a local index]
  H[Work with your current assistant] --> I[Ask to wrap up or hand off]
  I --> J[The project keeper updates notes and the board]
  J --> K[The next assistant resumes from the board]
  K --> H
```

The setup administrator handles the initial import. Your working assistant edits the actual project files. At your request, the keeper compares new decisions with the previous project state. The project ID determines which keeper is responsible, even when one tool serves several projects. Nothing wakes up nightly or runs continuously.

| What you might say | Skill | Result |
| --- | --- | --- |
| “Let's stop here for today.” | [session-handoff](skills/session-handoff/SKILL.md) | Send new requests, corrections, results, and open questions to this project's keeper. |
| “Summarize this session.” | [project-maintenance](skills/project-maintenance/SKILL.md) | Update the record, current state, and board, including when and what was reviewed. |
| “I'm switching assistants.” | [project-handoff](skills/project-handoff/SKILL.md) | Save `HANDOFF.md` and a dated snapshot with the next step and work already completed. |
| “The project is finished. Review it.” | [project-retrospective](skills/project-retrospective/SKILL.md) | Check decisions against outcomes. Save a lesson only if the evidence supports it. |

The first two requests start the same routine workflow. Say either one. Routine summaries and handoffs leave long-term cards unchanged. You can also request a single lesson while the project continues. See [sample prompts](提示词.md) and [review steps](管理员复核.md).

## Where your files live

```text
D:\AI\
├─ SuperAgent\                 Code, documentation, and skills
└─ Superagent-Data\            Private data outside the Git checkout
   ├─ AGENTS.md                Local operating rules
   ├─ AgentWorkspace\          Short-term project records
   │  ├─ 首页.md               Project directory
   │  └─ 项目\<id>\            Board, notes, current state, and handoffs
   ├─ 英语素材\                 Preferences, phrases, errors, progress, and lessons
   ├─ myprofile\               Source cards, index, project cards, and weekly reviews
   └─ 管理\                    Tool choices, reviews, missing imports, and receipts
```

Setup creates the basic layout. Further files appear as you work. Back up the entire private directory. The importer reads local files, but the selected text enters the current assistant's conversation. Check what a cloud model may receive before granting access. Keep secrets out of prompts, configuration examples, and command lines.

## Quick setup for the administrator

Start in the empty directory the user selected. Read [AGENTS.md](AGENTS.md) before proceeding. The PowerShell example requires Python 3.10 or later and a local filesystem that supports hard links. You can also [download this branch as a ZIP](https://github.com/qinpai/SuperAgent/archive/refs/heads/feature/english-learning.zip), extract it, and enter the folder containing `superagent.py`.

```powershell
git clone --branch feature/english-learning --single-branch https://github.com/qinpai/SuperAgent.git SuperAgent
Set-Location -LiteralPath .\SuperAgent
python -B -X utf8 superagent.py setup
python -B -X utf8 superagent.py tools
```

1. Check `ready`. Ask the question in `workers.question`. Retain existing choices and leave unconfigured roles off. During setup, do not launch workers, call built-in subagents, or test with real user data.
2. Confirm the allowed sources, projects, dates, exclusions, and model access. Follow [bootstrap-history](skills/bootstrap-history/SKILL.md). DeepSeek Harness imports require Python 3.14+ with Zstandard support or the `zstandard` package in an isolated environment.
3. Report coverage, missing items, enabled tools, and how to resume. Seal only with confirmation. Each private directory supports one initial batch. You can start empty and register new projects after sealing with `register`.
4. To enable practice, first verify that `english` is the intended project. For a new English-only workspace with no history, pass `{"english":{"name":"英语口语练习","sources":[]}}` to `plan`. Run `audit` and, after the user confirms, `seal`. Skip these steps for an already sealed library. Run `python -B -X utf8 superagent.py english-setup` once. Use `english-resume` for later sessions and `english-resume --week YYYY-Www` for a specific review week.

For an existing installation, verify the checkout and preserve local changes. You can keep a second checkout named `SuperAgent-English` next to the original one and point both to the same private data directory. Use `git pull --ff-only` on the same branch or unpack a new ZIP alongside the old copy. Reuse the private directory and tool choices. You do not need to repeat the import. The `setup` command reports the local `handoff_skill` path. Assistants that do not load project rules automatically can use the [resume prompt](提示词.md#在其他会话接续工作).

Optional offline checks use temporary data and simulated external tools.

```powershell
python -B -X utf8 demo.py
python -B -X utf8 -m unittest discover -s tests -v
```

## Future work

Ideas under consideration include a mobile project dashboard, comparisons of local services and discounts, study lists built from authorized course materials, and research updates based on recent papers and lab notes. The author plans to share workflows after trying them in daily use.

## License and credits

Code and documentation are available under the [MIT license](LICENSE). The three brand icons come from `@lobehub/icons-static-svg` 1.107.0. The [upstream license](assets/LICENSE-icons.txt) is included. The Chinese architecture diagram also uses these icons. DeepSeek's icon identifies the DeepSeek Harness import source. Trademarks belong to their respective owners. This project is independent of those brands.
