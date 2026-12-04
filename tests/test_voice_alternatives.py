import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from handlers import food
from states.food import FoodStates
from services.transcription import TranscriptionError, VoiceNotConfigured, NOT_HEARD
from tests.test_voice_food import Voice


def state():
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))


@pytest.mark.parametrize('error,temporary', [
    (TranscriptionError('Сервис распознавания речи не ответил. Попробуй ещё раз.'), True),
    (VoiceNotConfigured('missing key'), True),
    (TimeoutError(), True),
    (TranscriptionError(NOT_HEARD), False),
])
def test_failed_voice_offers_direct_alternatives(monkeypatch, error, temporary):
    async def run():
        s = state()
        await s.set_state(FoodStates.correcting_weight)
        status = SimpleNamespace(message_id=55, edit_text=AsyncMock())
        message = Voice([])
        message.answer = AsyncMock(return_value=status)
        monkeypatch.setattr(food, '_ensure_onboarded', AsyncMock(return_value=object()))
        monkeypatch.setattr(food, 'transcribe', AsyncMock(side_effect=error))
        parse = AsyncMock()
        monkeypatch.setattr(food, 'analyze_moment', parse)
        await food.handle_food_voice(message, s)
        text = status.edit_text.call_args.args[0]
        assert (text == food.VOICE_UNAVAILABLE) == temporary
        if not temporary:
            assert NOT_HEARD in text
        buttons = status.edit_text.call_args.kwargs['reply_markup'].inline_keyboard
        assert [row[0].callback_data for row in buttons] == [food.VOICE_TEXT, food.VOICE_PHOTO]
        assert await s.get_state() == FoodStates.waiting_input.state
        parse.assert_not_awaited()
    asyncio.run(run())


@pytest.mark.parametrize('choice,word', [(food.VOICE_TEXT, 'Напиши'), (food.VOICE_PHOTO, 'Пришли фото')])
def test_buttons_prompt_without_saving_or_leaving_input(choice, word):
    async def run():
        s = state()
        await s.set_state(FoodStates.waiting_input)
        await s.update_data(voice_fallback_message_id=55)
        callback = SimpleNamespace(data=choice, answer=AsyncMock(), message=SimpleNamespace(
            message_id=55, edit_text=AsyncMock()))
        await food.choose_voice_alternative(callback, s)
        assert word in callback.message.edit_text.call_args.args[0]
        assert await s.get_state() == FoodStates.waiting_input.state
        callback.answer.assert_awaited_once()
    asyncio.run(run())


def test_old_button_does_not_interrupt_another_flow():
    async def run():
        s = state()
        await s.set_state(FoodStates.confirming)
        await s.update_data(voice_fallback_message_id=55, analysis={'name': 'Soup'})
        callback = SimpleNamespace(data=food.VOICE_TEXT, answer=AsyncMock(), message=SimpleNamespace(
            message_id=55, edit_text=AsyncMock()))
        await food.choose_voice_alternative(callback, s)
        assert await s.get_state() == FoodStates.confirming.state
        assert (await s.get_data())['analysis'] == {'name': 'Soup'}
        callback.message.edit_text.assert_not_awaited()
    asyncio.run(run())
