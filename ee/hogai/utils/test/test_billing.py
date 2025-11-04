import asyncio
from typing import Any

from posthog.test.base import BaseTest

from langchain_core.runnables import RunnableConfig
from parameterized import parameterized

from ee.hogai.graph.base import AssistantNode
from ee.hogai.utils.billing import billable, is_billable, set_billable
from ee.hogai.utils.types import AssistantState


class TestSetBillable(BaseTest):
    def test_set_billable_sets_metadata(self):
        config: dict[str, Any] = {}
        set_billable(config, is_billable=True)

        self.assertEqual(config["metadata"]["$ai_billable"], True)

    def test_set_billable_updates_existing_flag(self):
        config: dict[str, Any] = {"metadata": {"$ai_billable": True}}
        set_billable(config, is_billable=False)

        self.assertEqual(config["metadata"]["$ai_billable"], False)

    def test_set_billable_creates_metadata_if_missing(self):
        config: dict[str, Any] = {}
        set_billable(config, is_billable=True)

        self.assertIn("metadata", config)
        self.assertEqual(config["metadata"]["$ai_billable"], True)


class TestIsBillable(BaseTest):
    @parameterized.expand(
        [
            ("session_summarization", False),
            ("search", False),
            ("root", True),
            ("query_executor", True),
            ("inkeep_docs", True),  # inkeep_docs is billable (not in excluded list)
        ]
    )
    def test_is_billable_decisions(self, name, expected):
        result = is_billable(name)
        self.assertEqual(result, expected)


class TestBillableDecorator(BaseTest):
    def test_decorator_marks_node_as_billable(self):
        config = RunnableConfig()

        class Node:
            @billable
            async def arun(self, state, config):
                return "result"

        node = Node()
        result: str = asyncio.run(node.arun({}, config))

        self.assertEqual(result, "result")
        self.assertEqual(config["metadata"]["$ai_billable"], True)

    def test_decorator_with_explicit_false_marks_as_non_billable(self):
        config = RunnableConfig()

        class Node:
            @billable(is_billable=False)
            async def arun(self, state, config):
                return "result"

        node = Node()
        result: str = asyncio.run(node.arun({}, config))

        self.assertEqual(result, "result")
        self.assertEqual(config["metadata"]["$ai_billable"], False)


class TestNodeIntegration(BaseTest):
    def _create_config(self):
        return RunnableConfig(configurable={"thread_id": None})

    async def test_node_with_billable_decorator_sets_flag_true(self):
        class BillableNode(AssistantNode):
            @property
            def node_name(self):
                return "test_billable"

            @billable
            async def arun(self, state, config):
                return None

        config = self._create_config()
        node = BillableNode(self.team, self.user)

        await node(AssistantState(messages=[]), config)

        self.assertEqual(config["metadata"]["$ai_billable"], True)

    async def test_node_without_decorator_defaults_to_non_billable(self):
        class NonBillableNode(AssistantNode):
            @property
            def node_name(self):
                return "test_non_billable"

            async def arun(self, state, config):
                return None

        config = self._create_config()
        node = NonBillableNode(self.team, self.user)

        await node(AssistantState(messages=[]), config)

        # Without decorator, metadata is not set (which defaults to non-billable in ClickHouse)
        # The external library only sets $ai_billable if it exists in metadata
        # If missing, ClickHouse query uses coalesce(..., 0) = not billed
        billable_value = config.get("metadata", {}).get("$ai_billable")
        # Should be either missing (None) or explicitly False - both mean non-billable
        self.assertIn(billable_value, [None, False])

    async def test_node_with_explicit_non_billable_decorator(self):
        class ExplicitNonBillableNode(AssistantNode):
            @property
            def node_name(self):
                return "test_explicit_non_billable"

            @billable(is_billable=False)
            async def arun(self, state, config):
                return None

        config = self._create_config()
        node = ExplicitNonBillableNode(self.team, self.user)

        await node(AssistantState(messages=[]), config)

        self.assertEqual(config["metadata"]["$ai_billable"], False)
