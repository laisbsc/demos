import logfire
from pydantic_ai import Agent, RunContext                                    

logfire.configure()
logfire.instrument_pydantic_ai()

support_agent = Agent(
    'gateway/openai:gpt-5.2',
    system_prompt=(
        'You are a support agent for an online store. Answer the customer concisely.'
    ),
    model_settings={'tool_choice':'none'},
)
 
@support_agent.tool
async def order_status(ctx: RunContext[None], order_id: str) -> str:
    """Look up the current status of an order by its ID."""
    fake_orders = {'A100': 'shipped, arriving Friday', 'A200': 'processing'}
    return fake_orders.get(order_id, 'no order found with that ID')
    
if __name__ == '__main__':
    result = support_agent.run_sync('Where is my order A100?')
    print(result.output)
