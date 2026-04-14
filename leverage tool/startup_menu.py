"""
Startup menu — runs before the main system starts.
Lets you choose which pipelines to activate for this session.
"""
import questionary
from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from rich import box

console = Console()


def show_banner():
    text = Text()
    text.append("LEVERAGE TOOL\n", style="bold white")
    text.append("Local AI Operations System\n", style="dim white")
    text.append("─────────────────────────\n", style="dim")
    text.append("Everything runs locally. You approve everything.\n", style="italic dim white")
    console.print(Panel(text, box=box.DOUBLE, border_style="bright_blue", padding=(1, 4)))
    console.print()


PIPELINE_CHOICES = [
    questionary.Choice(
        title="📹  Content Pipeline          Generate video ideas → Opal → download videos",
        value="content",
        checked=True,
    ),
    questionary.Choice(
        title="🏢  Business Lead Gen         Find local businesses to pitch AI services",
        value="leads",
        checked=True,
    ),
    questionary.Choice(
        title="📱  Instagram Creator Leads   Find self-improvement creators for outreach",
        value="instagram",
        checked=False,
    ),
]


def run_menu() -> dict:
    """
    Shows the startup selection menu.
    Returns dict of enabled pipelines: {"content": bool, "leads": bool, "instagram": bool}
    """
    show_banner()

    console.print("[bold white]Select which pipelines to run this session:[/bold white]")
    console.print("[dim](SPACE to toggle, ENTER to confirm, A to select all)[/dim]\n")

    selected = questionary.checkbox(
        "",
        choices=PIPELINE_CHOICES,
        style=questionary.Style([
            ("checkbox",         "fg:#00bfff bold"),
            ("checkbox-selected","fg:#00ff88 bold"),
            ("highlighted",      "fg:#ffffff bold"),
            ("pointer",          "fg:#00bfff bold"),
        ]),
    ).ask()

    if selected is None:
        # User hit Ctrl+C
        console.print("\n[dim]Cancelled. Exiting.[/dim]")
        raise SystemExit(0)

    if not selected:
        console.print("\n[yellow]Nothing selected — nothing will be scheduled.[/yellow]")
        console.print("[dim]You can still trigger pipelines manually via Telegram (/content, /leads, /instagram)[/dim]\n")

    config = {
        "content":   "content"   in selected,
        "leads":     "leads"     in selected,
        "instagram": "instagram" in selected,
    }

    # Print summary
    console.print()
    lines = []
    for key, label in [("content", "Content Pipeline"), ("leads", "Business Lead Gen"), ("instagram", "Instagram Creator Leads")]:
        status = "[green]ON[/green]" if config[key] else "[dim]off[/dim]"
        lines.append(f"  {label:<30} {status}")

    console.print(Panel(
        "\n".join(lines),
        title="[bold]Session Config[/bold]",
        border_style="bright_blue",
        box=box.ROUNDED,
        padding=(0, 2),
    ))
    console.print()

    return config
