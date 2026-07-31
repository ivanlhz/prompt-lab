"""Prueba end-to-end del MCP vía protocolo stdio (como hará Claude Code)."""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "image_mcp.server"],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("TOOLS:", [t.name for t in tools.tools])

            # 1) list_image_providers
            res = await session.call_tool("list_image_providers", {})
            print("\n--- list_image_providers ---")
            print(res.content[0].text[:400])

            # 2) generate_image (OpenAI, prueba del segundo provider vía MCP)
            print("\n--- generate_image (openai) ---")
            res = await session.call_tool(
                "generate_image",
                {
                    "prompt": (
                        "Hyperrealistic close-up portrait photograph of a 25 year old woman "
                        "with long natural red hair, green eyes, flawless clear skin with "
                        "absolutely NO freckles, soft window light, 85mm lens, photorealistic"
                    ),
                    "provider": "openai",
                    "image_size": "1024x1536",
                    "quality": "high",
                    "filename": "redhead-openai-mcp-test",
                },
            )
            print("isError:", res.isError)
            print(res.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
