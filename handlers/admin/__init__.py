from aiogram import Dispatcher
from handlers.admin.start import register_admin_start
from handlers.admin.zayavka_recent import register_zayavka_recent
from handlers.admin.supplier_bill import register_supplier_bill
from handlers.admin.funds_view import register_funds_view  # 10.12: 💰 фонды Точки — /fonds, лист «Фонды»
from handlers.admin.plan_view import register_plan_view  # 10.12: 📊 бюджет месяца — /plan, лист «План»
from handlers.admin.bill_list import register_bill_list  # 11.12: 🧾 /scheta — счета поставщиков с кнопками
from handlers.admin.zayavka_link_cmd import register_zayavka_link  # 11.12: 📎 заявка → к заказу
from handlers.admin.order_marks_ui import register_order_card_marks  # 11.12: ✅ ЭДО и ЭТрН в карточке заказа
from handlers.admin.edo_date import register_edo_date  # 17.12: дата отправки при отметке ЭДО
from handlers.admin.etrn_remind import register_etrn_remind  # 11.12: напоминание про неподписанную ЭТрН
from handlers.admin.model_view import register_model_view  # 11.12: /model — финансовая модель (этап C)
from handlers.admin.day_view import register_day_view  # 12.12: /den — итог дня (выручка, км, ₽/км)
from handlers.admin.model_edit import register_model_edit  # 12.12: кнопки /model — ставка, рейсы, факт
from handlers.admin.agent_inbox import register_agent_inbox  # 12.12: /checks + входящие для агента
from handlers.admin.shift_cancel import register_shift_cancel
from handlers.admin.doc_share import register_doc_share
from handlers.admin.to_send_menu import register_to_send
from handlers.admin.bank_check_now import register_bank_check_now
from handlers.admin.riders import register_admin_riders
from handlers.admin.orders import register_admin_orders
from handlers.admin.balance import register_admin_balance
from handlers.admin.eto_update import register_admin_eto
from handlers.admin.docs import register_admin_docs
from handlers.admin.report import register_admin_report
from handlers.admin.customer_source import register_customer_source
from handlers.admin.settings import register_admin_settings
from handlers.admin.zayavka import register_admin_zayavka
from handlers.admin.zayavka_edit import register_admin_zayavka_edit
from handlers.admin.self_update import register_self_update
from handlers.admin.bank_docs import register_bank_docs
from handlers.admin.bank_jobs import register_bank_jobs
from handlers.admin.bank_pick import register_bank_pick
from handlers.admin.car_body import register_car_body
from handlers.admin.zayavka_more import register_zayavka_more
from handlers.admin.brand import register_brand
from handlers.admin.mail_sign import register_mail_sign
from handlers.admin.bank_post import register_bank_post
from handlers.admin.bank_scans import register_bank_scans
from handlers.admin.post_check import register_post_check
from handlers.admin.pack import register_pack
from handlers.admin.notes import register_notes
from handlers.admin.mail_check import register_mail_check
from handlers.admin.doc_intake import register_doc_intake
from handlers.admin.bank_spend import register_bank_spend
from handlers.admin.zayavka_sign import register_zayavka_sign
from handlers.admin.mail_reply import register_mail_reply
from handlers.admin.driver_files import register_driver_files
from handlers.admin.order_docs import register_order_docs
from handlers.admin.glue_cmd import register_glue_cmd
from handlers.admin.receipt_send import register_receipt_send
from handlers.admin.track_send import register_track_send
from handlers.admin.drive_sync import register_drive_sync
from handlers.admin.post_addr import register_post_addr
from handlers.admin.req_ask import register_req_ask
from handlers.admin.mail_add import register_mail_add  # 14.12: ➕ почта заказчика (запрос реквизитов/карточки)
from handlers.admin.contract_send import register_contract_send  # 14.12: 📄 отправить договор на согласование
from handlers.admin.fuel_bank import register_fuel_bank
from handlers.admin.call_list import register_call_list
from handlers.admin.avito_week import register_avito_week
from handlers.admin.card_request import register_card_request
from handlers.admin.driver_docs import register_driver_docs
from handlers.admin.pay_ask_reply import register_pay_ask_reply
from handlers.admin.pay_pick import register_pay_pick
from handlers.admin.gpt_check import register_gpt_check
from handlers.admin.pochta_token_cmd import register_pochta_token
from handlers.admin.pochta_letter import register_pochta_letter
from handlers.admin.print_pack import register_print_pack
from handlers.admin.bank_group import register_bank_group
from handlers.admin.orders_list import register_orders_list
from handlers.admin.unload_view import register_unload_view  # 15.12: 🚚 факт разгрузки (/razgruzka, кнопка в карточке)


def register_admin(dp: Dispatcher):
    register_admin_report(dp)
    register_customer_source(dp)
    register_admin_settings(dp)
    register_admin_zayavka(dp)
    register_admin_zayavka_edit(dp)
    register_self_update(dp)
    register_order_docs(dp)  # 1.12: «📤 Документы заказчику»
    register_glue_cmd(dp)  # 1.12: /glue — заявка к уже начатому заказу
    register_receipt_send(dp)  # 1.12: чек Почты заказчику → срок пошёл
    register_track_send(dp)  # 7.12: 📮 Трек заказчику — кнопка в карточке заказа
    register_drive_sync(dp)  # 8.12: /drive — догрузить документы водителей на Диск
    register_post_addr(dp)  # 1.12: ✉️ запросить почтовый адрес для оригиналов
    register_req_ask(dp)  # 9.12: ✉️ запросить реквизиты (карточку) заказчика
    register_mail_add(dp)  # 14.12: ➕ указать почту заказчика и сразу запросить реквизиты/карточку
    register_contract_send(dp)  # 14.12: 📄 отправить договор заказчику на согласование (/dogovor)
    register_fuel_bank(dp)  # 9.12: сверка заправок с банком
    register_call_list(dp)  # 9.12: «📞 Кому позвонить»
    register_avito_week(dp)  # 9.12: 📊 /avito — Авито за неделю
    register_card_request(dp)  # 2.12: 📇 /kartochka — запросить карточку предприятия
    register_driver_docs(dp)  # 2.12: 🪪 /voditel — ВУ и СНИЛС для путевого листа
    register_pay_ask_reply(dp)  # 2.12: ответ заказчика о дате оплаты
    register_pay_pick(dp)  # 2.12: платёж за несколько рейсов — какие оплачены
    register_gpt_check(dp)  # 1.12: /gpt — работает ли нейросеть
    register_pochta_token(dp)  # 1.12: /pochta_token — токен API трекинга Почты (сообщение удаляется)
    register_bank_check_now(dp)  # 7.12: 🔄 проверить оплаты сейчас
    register_to_send(dp)  # 7.12: 📮 какие оригиналы не отправлены — и одним письмом
    register_doc_share(dp)  # 7.12: документы в мессенджеры — себе или заказчику (ссылка-приглашение)
    register_shift_cancel(dp)  # 7.12: смена открыта по ошибке — закрыть без пробега (водитель/админ)
    register_supplier_bill(dp)  # 7.12: счета поставщиков — платёжка на подпись в Точке, оплачено, срок; /tochka_token
    register_funds_view(dp)  # 10.12: /fonds — фонды Точки
    register_plan_view(dp)  # 10.12: /plan — бюджет месяца
    register_bill_list(dp)  # 11.12: /scheta — неоплаченные счета поставщиков заново, с кнопками
    register_zayavka_link(dp)  # 11.12: 📎 привязать заявку к заказу (печать пакетом берёт главную)
    register_order_card_marks(dp)  # 11.12: ✅ «счёт и акт по ЭДО», «ЭТрН оформлена/подписана»
    register_edo_date(dp)  # 17.12: после «Отправил по ЭДО» — выбрать дату отправки
    register_etrn_remind(dp)  # 11.12: «⏳ Ещё ждём» — отложить напоминание про ЭТрН
    register_model_view(dp)  # 11.12: /model — рейсы, км, ставка → прибыль и безубыточность
    register_day_view(dp)  # 12.12: /den — итог дня и норма ₽ за км
    register_model_edit(dp)  # 12.12: ✏️ ставка/рейсов, 🔄 взять месяц, 📊 пересчитать
    register_agent_inbox(dp)  # 12.12: /checks — сверка календаря, результат агенту в файл
    register_zayavka_recent(dp)  # 3.12: 🗂 /zayavki — открыть заявку заново (пришла в MAX, подписать в Telegram)
    from handlers.admin.f103_btn import register_f103
    register_f103(dp)  # 8.12: Ф103 — по кнопке
    register_pochta_letter(dp)  # 1.12: 📮 /pismo — заказное письмо через «Почта Бизнес»; /pochta_otpravka — ключи
    register_print_pack(dp)  # 1.12: 🖨 /pechat — счёт, акт, конверт, Ф103 одним PDF
    register_bank_group(dp)  # 1.12: 🧾 одним счётом на несколько рейсов
    register_orders_list(dp)  # 1.12: 📦 Заказы — список и карточка заказа с кнопками
    register_unload_view(dp)  # 15.12: 🚚 факт разгрузки — /razgruzka N, кнопка в карточке заказа
    register_bank_docs(dp)
    register_bank_jobs(dp)
    register_bank_pick(dp)
    register_car_body(dp)
    register_zayavka_more(dp)
    register_brand(dp)
    register_mail_sign(dp)
    register_bank_post(dp)
    register_bank_scans(dp)
    register_post_check(dp)
    register_pack(dp)
    register_notes(dp)
    register_mail_check(dp)
    register_doc_intake(dp)
    register_bank_spend(dp)
    register_zayavka_sign(dp)
    register_mail_reply(dp)
    register_driver_files(dp)
    register_admin_start(dp)
    register_admin_riders(dp)
    register_admin_orders(dp)
    register_admin_balance(dp)
    register_admin_eto(dp)
    register_admin_docs(dp)
