package ru.vomatix

import android.app.AlertDialog
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Intent
import android.content.Context
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.os.*
import android.text.InputType
import android.view.View
import android.view.MotionEvent
import android.view.ScaleGestureDetector
import android.view.GestureDetector
import android.widget.*
import androidx.activity.enableEdgeToEdge
import androidx.activity.SystemBarStyle
import androidx.activity.OnBackPressedCallback
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.NotificationCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import org.json.*
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

class MainActivity : AppCompatActivity() {
    private val worker=Executors.newSingleThreadExecutor()
    private val detailWorker=Executors.newSingleThreadExecutor()
    private val handler=Handler(Looper.getMainLooper())
    private val blue=Color.rgb(39,116,95)
    private val ink=Color.rgb(32,34,38)
    private val muted=Color.rgb(103,112,107)
    private val paper=Color.rgb(246,247,244)
    private val green=Color.rgb(35,115,79)
    private val red=Color.rgb(179,50,63)
    private lateinit var root:LinearLayout
    private lateinit var content:LinearLayout
    private lateinit var status:TextView
    private lateinit var tabs:LinearLayout
    private var active=false
    private var busy=false
    private var refreshRequested=false
    private var section=0
    private var user:JSONObject?=null
    private var runs=JSONArray()
    private var episodes=JSONArray()
    private var jobs=JSONArray()
    private var routes=JSONArray()
    private var notifications=JSONArray()
    private var routePairs=JSONArray()
    private var detail:JSONObject?=null
    private var current:JSONObject?=null
    private var tickIndex=0
    private var online=false
    private var workspaceSnapshot=""
    private var workspaceReady=false
    private var simulatorAvailable=false
    private var runRequestId=0
    private var loadingRunDialog:AlertDialog?=null
    private var playback:Runnable?=null
    private var playbackButton:Button?=null
    private fun stopReplay(){
        playback?.let{handler.removeCallbacks(it)};playback=null
        playbackButton?.apply{text="Воспроизвести";setCompoundDrawables(nativeIcon(android.R.drawable.ic_media_play,17,Color.WHITE),null,null,null)}
    }
    private val prefs by lazy { getSharedPreferences("vektor",MODE_PRIVATE) }
    private val poll=object:Runnable { override fun run(){ if(active&&token().isNotEmpty()){ refresh();handler.postDelayed(this,5000) } } }
    private fun dp(v:Int)=(v*resources.displayMetrics.density).toInt()
    private fun token()=prefs.getString("session","")!!
    private fun server()=prefs.getString("server","https://194.67.113.113")!!.trimEnd('/')
    private fun background(color:Int)=GradientDrawable().apply{setColor(color);cornerRadius=dp(12).toFloat()}
    private fun outlined(color:Int=Color.rgb(227,230,223))=background(Color.WHITE).apply{setStroke(dp(1),color)}
    private fun input()=EditText(this).apply{background=outlined();setTextColor(ink);setHintTextColor(muted);textSize=14f;minHeight=dp(50);setPadding(dp(14),dp(12),dp(14),dp(12))}
    private fun column()=LinearLayout(this).apply{orientation=LinearLayout.VERTICAL}
    private fun row()=LinearLayout(this).apply{orientation=LinearLayout.HORIZONTAL;gravity=android.view.Gravity.CENTER_VERTICAL}
    private fun text(value:String,size:Float=14f,color:Int=ink,bold:Boolean=false)=TextView(this).apply{text=value;textSize=maxOf(size,12f);setTextColor(color);includeFontPadding=false;setLineSpacing(dp(2).toFloat(),1f);if(bold)setTypeface(null,Typeface.BOLD)}
    private fun space(parent:LinearLayout,h:Int){parent.addView(View(this),LinearLayout.LayoutParams(1,dp(h)))}
    private fun nativeIcon(id:Int,size:Int,color:Int)=getDrawable(id)?.mutate()?.apply{setTint(color);setBounds(0,0,dp(size),dp(size))}
    private fun button(title:String,iconId:Int=0,action:()->Unit)=Button(this).apply{
        text=title;isAllCaps=false;stateListAnimator=null;elevation=0f;textSize=14f;setTextColor(Color.WHITE);background=background(ink);minHeight=dp(48);setPadding(dp(14),dp(10),dp(14),dp(10));setOnClickListener{action()}
        if(iconId!=0){setCompoundDrawables(nativeIcon(iconId,17,Color.WHITE),null,null,null);compoundDrawablePadding=dp(8)}
    }
    private fun clock(v:Double)=String.format(java.util.Locale.ROOT,"%d:%02d",(v/60).toInt(),(v%60).toInt())
    private fun number(v:Double)=String.format(java.util.Locale.ROOT,"%.2f",v)
    private fun place(key:String)=mapOf("warehouse" to "Склад","shop_a" to "Цех А","shop_b" to "Цех Б","charger" to "Зарядная станция")[key]?:key
    private fun family(key:String)=mapOf("vector" to "VeMOtex","baseline" to "Базовый","import" to "Импорт")[key]?:key
    private fun label(key:String)=mapOf("moving" to "Движение","waiting" to "Остановка","lost" to "Потеря ориентации","arrived" to "Прибытие","estop" to "Аварийный стоп","pose_error" to "Ошибка оценки позы","running" to "Выполняется","completed" to "Завершён","failed" to "Ошибка","queued" to "В очереди","off_target" to "Вне точки доставки")[key]?:key
    private fun eventDescription(raw:String):String=when{
        raw.startsWith("LOCALIZATION_ACQUIRED:")->"Положение определено"
        raw.startsWith("LIDAR_DEGRADED:")->"Обзор лидара ограничен"
        raw.startsWith("person near")->"Пешеход рядом"
        raw.startsWith("too close")->"Объект слишком близко"
        raw.startsWith("obstacle ahead")->"Препятствие впереди"
        else->raw
    }

    override fun onCreate(state:Bundle?){
        super.onCreate(state);enableEdgeToEdge(statusBarStyle=SystemBarStyle.light(paper,paper),navigationBarStyle=SystemBarStyle.light(paper,paper))
        onBackPressedDispatcher.addCallback(this,object:OnBackPressedCallback(true){override fun handleOnBackPressed(){
            if(detail!=null){detail=null;render()}else{isEnabled=false;onBackPressedDispatcher.onBackPressed();isEnabled=true}
        }})
        notificationSetup();if(token().isEmpty())showLogin()else{scheduleBackgroundNotifications();showWorkspace()}
    }
    private fun scheduleBackgroundNotifications(){
        val task=JobInfo.Builder(714,ComponentName(this,RouteNotificationJob::class.java))
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).setPeriodic(15*60*1000L).build()
        (getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).schedule(task)
    }
    private fun notificationSetup(){
        val manager=getSystemService(NotificationManager::class.java)
        if(Build.VERSION.SDK_INT>=26)manager.createNotificationChannel(NotificationChannel("vector_alerts","VeMOtex · маршруты",NotificationManager.IMPORTANCE_HIGH))
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS),100)
    }
    private fun showSystemNotifications(items:JSONArray){
        if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)return
        val previous=prefs.getInt("last_notification_"+(user?.optString("code")?:""),0)
        var newest=previous
        for(i in 0 until items.length()){
            val item=items.getJSONObject(i);val id=item.getInt("id");newest=maxOf(newest,id)
            if(id<=previous||item.optString("kind") !in listOf("intervention","confirmation"))continue
            val pending=PendingIntent.getActivity(this,id,Intent(this,MainActivity::class.java),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            val message=item.getString("message")
            val n=NotificationCompat.Builder(this,"vector_alerts").setSmallIcon(android.R.drawable.ic_dialog_alert)
                .setContentTitle(if(item.getString("kind")=="intervention")"VeMOtex · требуется вмешательство" else "VeMOtex · подтвердите возврат")
                .setContentText(message).setStyle(NotificationCompat.BigTextStyle().bigText(message)).setAutoCancel(true).setContentIntent(pending).build()
            (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify(id,n)
        }
        if(newest>previous)prefs.edit().putInt("last_notification_"+(user?.optString("code")?:""),newest).apply()
    }
    private fun setRoot(){
        root=column().apply{setBackgroundColor(paper)}
        setContentView(root)
        ViewCompat.setOnApplyWindowInsetsListener(root){v,i->val b=i.getInsets(WindowInsetsCompat.Type.systemBars());v.setPadding(b.left,b.top,b.right,b.bottom);i}
        root.post{ViewCompat.requestApplyInsets(root)}
    }
    override fun onStart(){super.onStart();active=true;if(token().isNotEmpty())handler.post(poll)}
    override fun onPause(){stopReplay();super.onPause()}
    override fun onStop(){active=false;handler.removeCallbacks(poll);stopReplay();super.onStop()}
    override fun onDestroy(){loadingRunDialog?.dismiss();worker.shutdownNow();detailWorker.shutdownNow();super.onDestroy()}
    private fun showLogin(){
        handler.removeCallbacks(poll);stopReplay();runRequestId++;loadingRunDialog?.dismiss();loadingRunDialog=null;setRoot();user=null;detail=null;online=false;workspaceSnapshot="";workspaceReady=false
        val container=column().apply{setPadding(dp(24),dp(28),dp(24),dp(30))}
        val scroll=ScrollView(this);scroll.addView(container);root.addView(scroll)
        val loginBrand=row();loginBrand.addView(ImageView(this).apply{setImageResource(R.drawable.vektor_logo);contentDescription="Логотип VeMOtex"},LinearLayout.LayoutParams(dp(48),dp(48)));loginBrand.addView(text("VeMOtex",30f,ink,true),LinearLayout.LayoutParams(-2,-2).apply{marginStart=dp(12)});container.addView(loginBrand);space(container,14);container.addView(text("ПРОЕКТ MIRUTEX",11f,muted,true));space(container,16)
        container.addView(text("Движение под контролем.",14f,muted).apply{gravity=android.view.Gravity.START});space(container,30)
        container.addView(text("Вход в рабочее пространство",23f,ink,true));space(container,10)
        container.addView(text("Карта площадки, рейсы и эпизоды по журналам симуляции.",14f,muted));space(container,28)
        container.addView(text("Код сотрудника",12f,muted))
        val code=input().apply{hint="Введите код";inputType=InputType.TYPE_CLASS_TEXT;setSingleLine();setTextColor(ink)}
        container.addView(code);space(container,18);container.addView(text("Пароль",12f,muted))
        val password=input().apply{hint="Введите пароль";inputType=InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD;setTextColor(ink);setSingleLine()}
        container.addView(password)
        val error=text("",12f,Color.rgb(220,85,105));container.addView(error);space(container,20)
        lateinit var submit:Button
        submit=button("Войти",android.R.drawable.ic_lock_idle_lock){
            val c=code.text.toString().trim();val p=password.text.toString()
            if(c.isEmpty()||p.isEmpty()){error.text="Введите код и пароль";return@button}
            val base=server();submit.isEnabled=false
            worker.execute{
                try{
                    val result=JSONObject(request(base,"/api/auth/login","POST",JSONObject().put("code",c).put("password",p),""))
                    runOnUiThread{prefs.edit().putString("session",result.getString("token")).putString("employee_code",result.getJSONObject("user").getString("code")).apply();user=result.getJSONObject("user");password.text.clear();scheduleBackgroundNotifications();showWorkspace();handler.removeCallbacks(poll);handler.post(poll)}
                }catch(e:Exception){runOnUiThread{error.text=e.message?:"Не удалось войти";submit.isEnabled=true}}
            }
        }
        container.addView(submit,LinearLayout.LayoutParams(-1,dp(50)));space(container,20)
        container.addView(text("Настроить адрес сервера",12f,blue).apply{setOnClickListener{settings()}})
    }
    private fun showWorkspace(){
        setRoot();val head=column().apply{setPadding(dp(20),dp(16),dp(20),dp(14));setBackgroundColor(paper)}
        val brand=row();brand.addView(ImageView(this).apply{setImageResource(R.drawable.vektor_logo);contentDescription="Логотип VeMOtex"},LinearLayout.LayoutParams(dp(34),dp(34)))
        brand.addView(text("VeMOtex",24f,ink,true),LinearLayout.LayoutParams(0,dp(36),1f).apply{marginStart=dp(10)})
        brand.addView(text("···",24f,ink,true).apply{gravity=android.view.Gravity.CENTER;background=outlined();isFocusable=true;contentDescription="Профиль и настройки";setOnClickListener{runRequestId++;detail=null;section=4;renderTabs();render()}},LinearLayout.LayoutParams(dp(44),dp(44)))
        head.addView(brand);space(head,10);status=text("Подключение…",12f,muted);head.addView(status);root.addView(head)
        val scroll=ScrollView(this).apply{isFillViewport=true};content=column().apply{setPadding(dp(16),dp(8),dp(16),dp(24))};scroll.addView(content);root.addView(scroll,LinearLayout.LayoutParams(-1,0,1f))
        tabs=row().apply{setPadding(dp(6),dp(8),dp(6),dp(8));setBackgroundColor(Color.WHITE)};root.addView(tabs);renderTabs();render()
    }
    private fun renderTabs(){
        tabs.removeAllViews()
        listOf("Прогоны","Рейсы","Эпизоды","Маршруты","Ещё").forEachIndexed{i,name->
            val color=if(i==section)blue else muted
            val glyph=NavigationGlyph(i,color).apply{setBounds(0,0,dp(22),dp(22))}
            val tab=text(name,10f,color,i==section).apply{textSize=10f;isFocusable=true;minimumHeight=dp(58);background=background(if(i==section)Color.rgb(237,243,233)else Color.WHITE);gravity=android.view.Gravity.CENTER;setPadding(0,dp(8),0,dp(6));setCompoundDrawables(null,glyph,null,null);compoundDrawablePadding=dp(6);contentDescription=name;setOnClickListener{runRequestId++;section=i;detail=null;renderTabs();render()}}
            tabs.addView(tab,LinearLayout.LayoutParams(0,-2,1f).apply{marginStart=dp(2);marginEnd=dp(2)})
        }
    }
    private fun card():LinearLayout=column().apply{setPadding(dp(18),dp(20),dp(18),dp(20));background=outlined();content.addView(this,LinearLayout.LayoutParams(-1,-2).apply{bottomMargin=dp(12)})}
    private class SessionExpired:Exception("Сессия истекла. Войдите снова")
    private fun request(base:String,path:String,method:String="GET",body:JSONObject?=null,bearer:String=token()):String{
        val c=URL(base+path).openConnection() as HttpURLConnection
        try{
            c.connectTimeout=10000;c.readTimeout=25000;c.requestMethod=method
            if(bearer.isNotEmpty())c.setRequestProperty("Authorization","Bearer $bearer")
            if(body!=null){c.doOutput=true;c.setRequestProperty("Content-Type","application/json");c.outputStream.use{it.write(body.toString().toByteArray(Charsets.UTF_8))}}
            val code=c.responseCode
            val result=(if(code in 200..299)c.inputStream else c.errorStream)?.bufferedReader(Charsets.UTF_8)?.use{it.readText()}?:""
            if(code==401&&bearer.isNotEmpty())throw SessionExpired()
            if(code !in 200..299)throw IllegalStateException(runCatching{JSONObject(result).optString("detail","Ошибка сервера")}.getOrDefault("Ошибка сервера $code"))
            return result
        }finally{c.disconnect()}
    }
    private fun failure(e:Exception){
        if(isDestroyed)return
        if(e is SessionExpired){prefs.edit().remove("session").apply();showLogin();Toast.makeText(this,e.message,Toast.LENGTH_LONG).show()}
        else{online=false;if(::status.isInitialized)status.apply{text="Нет связи · последние полученные данные";setTextColor(red)};Toast.makeText(this,e.message?:"Ошибка сети",Toast.LENGTH_SHORT).show();if(detail==null)render(true)}
    }
    private fun refresh(){
        if(token().isEmpty()||!active)return
        if(busy){refreshRequested=true;return}
        busy=true;val base=server();val session=token()
        worker.execute{try{
            val raw=request(base,"/api/workspace",bearer=session);val data=JSONObject(raw)
            runOnUiThread{if(!isDestroyed&&token()==session){val changed=workspaceSnapshot!=raw||!online;workspaceReady=true;simulatorAvailable=data.optBoolean("simulator_available");workspaceSnapshot=raw;runs=data.getJSONArray("runs");episodes=data.getJSONArray("episodes");jobs=data.getJSONArray("jobs");routes=data.optJSONArray("routes")?:JSONArray();routePairs=data.optJSONArray("route_pairs")?:JSONArray();notifications=data.optJSONArray("notifications")?:JSONArray();user=data.getJSONObject("user");showSystemNotifications(notifications);online=true;status.setTextColor(muted);status.text=(user?.getString("name")?:"")+" · "+(user?.getString("code")?:"")+" · синхронизировано";if(detail==null&&changed)render(true)};busy=false;if(refreshRequested){refreshRequested=false;refresh()}}
        }catch(e:Exception){runOnUiThread{busy=false;if(token()==session)failure(e);if(refreshRequested){refreshRequested=false;refresh()}}}}
    }
    private fun render(preserveScroll:Boolean=false){
        if(!::content.isInitialized)return
        val scroller=content.parent as? ScrollView
        val oldScroll=if(preserveScroll)scroller?.scrollY?:0 else 0
        stopReplay()
        playbackButton=null
        content.removeAllViews()
        if(!workspaceReady){content.addView(ProgressBar(this));space(content,14);content.addView(text(if(online)"Загрузка рабочего пространства…" else "Ожидаем данные сервера. Проверьте подключение.",14f,muted));return}
        if(detail!=null){renderDetail();scroller?.post{scroller.scrollTo(0,oldScroll)};return}
        when(section){
            0->{
                content.addView(text("Прогоны",24f,ink,true));space(content,6)
                content.addView(text("Записанные результаты симуляции",12f,muted));space(content,17)
                val summary=card();summary.addView(text("Состояние сервера",16f,ink,true));space(summary,8);summary.addView(text(if(!online)"Нет соединения" else if(!simulatorAvailable)"Симулятор недоступен" else if((0 until jobs.length()).any{jobs.getJSONObject(it).getString("status") in listOf("queued","running")})"Выполняется серверное задание" else "Симулятор готов к запуску",14f,if(online)blue else red,true));space(summary,14)
                val stats=row()
                val values=listOf(Triple(runs.length().toString(),"Прогонов",blue),Triple(runsCountDeliveries().toString(),"Доставок",green),Triple(episodes.length().toString(),"Эпизодов",red))
                for((value,title,color) in values){val item=column().apply{setPadding(dp(6),dp(9),dp(6),dp(9));background=background(paper)};item.addView(text(value,20f,color,true));space(item,3);item.addView(text(title,10f,muted));stats.addView(item,LinearLayout.LayoutParams(0,-2,1f).apply{marginEnd=dp(5)})}
                summary.addView(stats);space(summary,9);summary.addView(text("Положение платформы доступно после завершения прогона: симулятор не передаёт live-телеметрию.",11f,muted))
                if(runs.length()==0)card().addView(text("Прогонов пока нет. Диспетчер может запустить симулятор или импортировать файлы.",14f,muted))
                for(i in 0 until jobs.length()){val j=jobs.getJSONObject(i);if(j.getString("status") in listOf("queued","running")){val c=card();c.addView(text(j.getString("scenario"),15f,blue,true).apply{setCompoundDrawables(nativeIcon(android.R.drawable.ic_media_play,16,blue),null,null,null);compoundDrawablePadding=dp(5)});c.addView(text(label(j.getString("status"))+" · seed "+j.getInt("seed"),12f,muted))}}
                for(i in 0 until runs.length()){
                    val r=runs.getJSONObject(i);val c=card()
                    c.addView(text(r.getString("scenario"),18f,ink,true));space(c,7)
                    c.addView(text(family(r.getString("family"))+" · seed "+r.getInt("seed")+" · #"+r.getString("id").take(6),11f,muted));space(c,14)
                    c.addView(text(number(r.getJSONObject("score").getDouble("total"))+" / 100",26f,blue,true));space(c,7)
                    c.addView(text("Время модели "+clock(r.getDouble("duration"))+" · Доставок "+r.getJSONObject("score").getInt("deliveries"),12f,muted));space(c,12)
                    c.addView(button("Открыть прогон"){openRun(r)})
                }
            }
            1->{
                content.addView(text("Рейсы",24f,ink,true));space(content,14)
                var count=0
                for(i in 0 until runs.length()){
                    val r=runs.getJSONObject(i);val trips=r.getJSONArray("trips")
                    for(k in 0 until trips.length()){
                        count++;val t=trips.getJSONObject(k);val c=card()
                        c.addView(text(place(t.getString("from"))+" → "+place(t.getString("to")),17f,ink,true));space(c,8)
                        c.addView(text(if(t.getBoolean("delivered"))"● Доставлено" else "● "+label(t.getString("reason")),12f,if(t.getBoolean("delivered"))Color.rgb(10,170,100)else Color.rgb(218,81,103)))
                        space(c,8);c.addView(text(r.getString("scenario")+" · "+family(r.getString("family"))+"\nМиссия "+t.getString("id")+" · "+clock(t.getDouble("t_end")-t.getDouble("t_start"))+"\nПройдено "+number(t.getDouble("distance"))+" м",12f,muted))
                        space(c,9);c.addView(button("Открыть на карте"){openRun(r,t.getDouble("t_start"))})
                    }
                }
                if(count==0)card().addView(text("В отчётах пока нет рейсов",14f,muted))
            }
            2->{
                content.addView(text("Эпизоды",24f,ink,true));space(content,14)
                if(episodes.length()==0)card().addView(text("Штрафных эпизодов в отчётах нет",15f,muted))
                for(i in 0 until episodes.length()){
                    val ep=episodes.getJSONObject(i);val c=card()
                    c.addView(text(label(ep.getString("type")),17f,ink,true));space(c,8)
                    c.addView(text(ep.getString("scenario")+" · "+clock(ep.getDouble("t_start"))+" — "+clock(ep.getDouble("t_end"))+"\nШтраф "+ep.getDouble("cost")+" балл.",12f,muted));space(c,10)
                    val run=(0 until runs.length()).map{runs.getJSONObject(it)}.find{it.getString("id")==ep.getString("run_id")}
                    if(run!=null)c.addView(button("Посмотреть эпизод"){openRun(run,ep.getDouble("t_start"))})
                    if(ep.isNull("confirmation"))c.addView(button("Принять в работу"){acknowledge(ep)})
                    else c.addView(text("Принят сотрудником "+ep.getJSONObject("confirmation").getString("actor"),12f,blue))
                }
            }
            3->renderRoutes()
            else->renderMore()
        }
        scroller?.post{scroller.scrollTo(0,oldScroll)}
    }
    private fun runsCountDeliveries():Int {var n=0;for(i in 0 until runs.length())n+=runs.getJSONObject(i).optJSONObject("score")?.optInt("deliveries")?:0;return n}
    private fun renderMore(){
        content.addView(text("Ещё",24f,ink,true));space(content,14)
        val profile=card();profile.addView(text(user?.optString("name")?:"Оператор",18f,ink,true));space(profile,5)
        profile.addView(text("Код: "+(user?.optString("code")?:"—")+" · "+(if(online)"На связи" else "Нет связи"),12f,muted))
        val connection=card();connection.addView(text("Подключение",17f,ink,true));space(connection,7)
        connection.addView(text(server(),12f,muted));space(connection,12)
        connection.addView(button("Настроить адрес сервера"){settings()})
        val account=card();account.addView(text("Аккаунт",17f,ink,true));space(account,12)
        account.addView(button("Выйти"){logout()})
        val note=card();note.addView(text("О данных",17f,ink,true));space(note,7)
        note.addView(text("Прогоны и карта воспроизводятся из сохранённых журналов. Статусы заданий обновляются при синхронизации с сервером.",12f,muted))
    }
    private fun renderRoutes(){
        content.addView(text("Маршруты",24f,ink,true));space(content,14)
        val intro=card();intro.addView(text("Задания операторов",18f,ink,true));space(intro,5)
        intro.addView(text("Симулятор выполняет задачи пакетно. Уведомления об остановках приходят после завершения прогона.",12f,muted));space(intro,10)
        intro.addView(button("Создать маршрут",android.R.drawable.ic_input_add){createRouteDialog()}.apply{isEnabled=online&&routePairs.length()>0})
        for(i in 0 until routes.length()){
            val route=routes.getJSONObject(i);val c=card();val origin=route.getString("origin");val dest=route.getString("destination")
            c.addView(text(place(origin)+" → "+place(dest)+(if(route.getInt("round_trip")==1)" → "+place(origin)else""),17f,ink,true));space(c,6)
            c.addView(text("#"+route.getString("id").take(6)+" · "+route.getString("scenario")+" · оператор "+route.getString("operator"),11f,muted));space(c,7)
            val names=mapOf("draft" to "Ожидает запуска","outbound_running" to "Едет туда","awaiting_return" to "Подтвердите отправку обратно","return_running" to "Едет обратно","completed" to "Завершён","failed" to "Ошибка","cancelled" to "Отменён")
            c.addView(text(names[route.getString("status")]?:route.getString("status"),13f,if(route.getString("status")=="failed")Color.rgb(220,85,105)else blue,true))
            if(!route.isNull("error")){space(c,5);c.addView(text(route.getString("error"),12f,Color.rgb(220,85,105)))}
            val permitted=user?.optString("role")=="dispatcher"||route.getString("operator")==user?.optString("code")
            if(permitted&&route.getString("status")=="draft"){space(c,10);c.addView(button("Запустить",android.R.drawable.ic_media_play){routeAction(route,"start")}.apply{isEnabled=online&&simulatorAvailable})}
            if(permitted&&route.getString("status")=="awaiting_return"){space(c,10);c.addView(button("Подтвердить возврат"){AlertDialog.Builder(this).setTitle("Отправить обратно?").setMessage("Будет запущен отдельный прогон обратного плеча.").setNegativeButton("Отмена",null).setPositiveButton("Отправить"){_,_->routeAction(route,"confirm-return")}.show()}.apply{isEnabled=online&&simulatorAvailable})}
            if(permitted&&route.getString("status") in listOf("draft","awaiting_return")){space(c,6);c.addView(button("Отменить"){routeAction(route,"cancel")}.apply{isEnabled=online})}
            for(key in listOf("outbound_run","return_run"))if(!route.isNull(key)){
                val run=(0 until runs.length()).map{runs.getJSONObject(it)}.find{it.getString("id")==route.getString(key)}
                if(run!=null){space(c,6);c.addView(button(if(key=="outbound_run")"Открыть прогон туда" else "Открыть прогон обратно"){openRun(run)})}
            }
        }
        if(routes.length()==0)card().addView(text("Маршрутов пока нет",13f,muted))
        val n=card();n.addView(text("Уведомления",17f,ink,true))
        for(i in 0 until minOf(notifications.length(),20)){
            val item=notifications.getJSONObject(i);space(n,9);n.addView(text(item.getString("message"),12f,if(item.getString("kind")=="intervention")Color.rgb(220,85,105)else ink))
        }
        if(notifications.length()==0){space(n,7);n.addView(text("Новых сообщений нет",12f,muted))}
    }
    private fun routeAction(route:JSONObject,action:String){
        if(!online){Toast.makeText(this,"Нет связи с сервером",Toast.LENGTH_SHORT).show();return}
        val base=server();val session=token();val path="/api/routes/"+route.getString("id")+"/"+action
        worker.execute{try{request(base,path,"POST",JSONObject(),session);runOnUiThread{refresh()}}catch(e:Exception){runOnUiThread{failure(e)}}}
    }
    private fun createRouteDialog(){
        if(!online){Toast.makeText(this,"Нет связи с сервером",Toast.LENGTH_SHORT).show();return}
        if(routePairs.length()==0){Toast.makeText(this,"На сервере нет доступных сценариев",Toast.LENGTH_LONG).show();return}
        val options=(0 until routePairs.length()).map{routePairs.getJSONObject(it)}
        val names=options.map{place(it.getString("origin"))+" → "+place(it.getString("destination"))+" · "+it.getString("scenario")}.toTypedArray()
        AlertDialog.Builder(this).setTitle("Выберите маршрут").setItems(names){_,index->
            val p=options[index];val reverse=options.any{it.getString("origin")==p.getString("destination")&&it.getString("destination")==p.getString("origin")&&it.getString("scenario")==p.getString("scenario")}
            val choices=if(reverse)arrayOf("Только туда","Туда и обратно")else arrayOf("Только туда")
            AlertDialog.Builder(this).setTitle("Тип рейса").setItems(choices){_,choice->
                val base=server();val session=token();val body=JSONObject().put("origin",p.getString("origin")).put("destination",p.getString("destination"))
                    .put("scenario",p.getString("scenario")).put("seed",7).put("round_trip",choice==1)
                worker.execute{try{request(base,"/api/routes","POST",body,session);runOnUiThread{refresh()}}catch(e:Exception){runOnUiThread{failure(e)}}}
            }.show()
        }.show()
    }
    private fun openRun(run:JSONObject,at:Double=0.0){
        val base=server();val session=token();val requestId=++runRequestId;val sourceSection=section
        loadingRunDialog?.dismiss()
        loadingRunDialog=AlertDialog.Builder(this).setTitle("Загрузка прогона")
            .setMessage("Читаем карту и журнал кадров…")
            .setView(ProgressBar(this))
            .setNegativeButton("Отмена"){_,_->runRequestId++;loadingRunDialog=null}
            .setOnCancelListener{runRequestId++;loadingRunDialog=null}.show()
        detailWorker.execute{try{val data=JSONObject(request(base,"/api/runs/"+run.getString("id"),bearer=session));runOnUiThread{if(token()==session&&!isDestroyed&&requestId==runRequestId&&section==sourceSection){loadingRunDialog?.dismiss();loadingRunDialog=null;current=run;detail=data;val ticks=data.getJSONArray("ticks");tickIndex=(0 until ticks.length()).firstOrNull{ticks.getJSONObject(it).getDouble("t")>=at}?:0;render()}}}catch(e:Exception){runOnUiThread{if(requestId==runRequestId&&token()==session){loadingRunDialog?.dismiss();loadingRunDialog=null;failure(e)}}}}
    }
    private fun renderDetail(){
        val data=detail?:return;val r=current?:return
        content.addView(text("← Назад",14f,blue,true).apply{setPadding(0,dp(4),0,dp(15));setOnClickListener{detail=null;render()}})
        content.addView(text("Карта маршрута",24f,ink,true));space(content,5)
        content.addView(text("Запись прогона · "+r.getString("scenario"),12f,muted));space(content,15)
        val c=card()
        val ticks=data.getJSONArray("ticks")
        if(ticks.length()==0){c.addView(text("В журнале нет кадров для воспроизведения",14f,red));return}
        tickIndex=tickIndex.coerceIn(0,ticks.length()-1)
        val missions=data.getJSONObject("header").optJSONArray("missions")
        val missionTitle=text("Площадка",17f,ink,true);c.addView(missionTitle);space(c,5)
        c.addView(text(family(r.getString("family"))+" · seed "+r.getInt("seed")+" · "+ticks.length()+" кадров",11f,muted));space(c,13)
        val map=RunMap(this,data.getJSONObject("header"),ticks,tickIndex)
        map.background=background(Color.rgb(242,244,238));map.clipToOutline=true
        c.addView(map,LinearLayout.LayoutParams(-1,dp(290)))
        space(c,10)
        val mapTools=row()
        fun mapTool(title:String,description:String,action:()->Unit):Button=Button(this).apply{text=title;contentDescription=description;isAllCaps=false;stateListAnimator=null;elevation=0f;textSize=13f;setTextColor(ink);background=outlined();minWidth=0;minimumWidth=0;setPadding(dp(5),0,dp(5),0);setOnClickListener{action()}}
        mapTools.addView(mapTool("−","Уменьшить карту"){map.zoomBy(1/1.4f)},LinearLayout.LayoutParams(dp(44),dp(44)))
        mapTools.addView(mapTool("+","Увеличить карту"){map.zoomBy(1.4f)},LinearLayout.LayoutParams(dp(44),dp(44)).apply{marginStart=dp(6)})
        mapTools.addView(mapTool("↺","Сбросить масштаб"){map.resetCamera()},LinearLayout.LayoutParams(dp(44),dp(44)).apply{marginStart=dp(6)})
        val zones=mapTool("Зоны","Показать или скрыть зоны"){map.showZones=!map.showZones;map.invalidate()}
        zones.setOnClickListener{map.showZones=!map.showZones;zones.setTextColor(if(map.showZones)blue else muted);map.invalidate()}
        zones.setTextColor(blue);mapTools.addView(zones,LinearLayout.LayoutParams(0,dp(44),1f).apply{marginStart=dp(6)})
        val estimateToggle=mapTool("Оценка","Показать или скрыть оценку положения"){map.showEstimate=!map.showEstimate;map.invalidate()}
        estimateToggle.setOnClickListener{map.showEstimate=!map.showEstimate;estimateToggle.setTextColor(if(map.showEstimate)blue else muted);map.invalidate()}
        estimateToggle.setTextColor(blue);mapTools.addView(estimateToggle,LinearLayout.LayoutParams(0,dp(44),1f).apply{marginStart=dp(6)})
        c.addView(mapTools)
        space(c,8)
        val legend=column().apply{visibility=View.GONE}
        val legendItems=listOf(Triple("━","Пройденный путь",blue),Triple("┄","Оценка положения",Color.rgb(176,123,56)),Triple("┄","Последующий записанный путь",Color.rgb(139,162,122)),Triple("■","Здание",Color.rgb(188,198,178)),Triple("■","Тень ГНСС",Color.rgb(114,150,174)),Triple("■","Ограничение скорости",Color.rgb(176,154,97)),Triple("■","Запрещённая зона",Color.rgb(186,127,119)))
        for((mark,title,color) in legendItems){val item=row();item.addView(text(mark,16f,color,true),LinearLayout.LayoutParams(dp(24),dp(28)));item.addView(text(title,12f,muted));legend.addView(item)}
        c.addView(text("Обозначения  ⌄",12f,blue,true).apply{minimumHeight=dp(44);gravity=android.view.Gravity.CENTER_VERTICAL;isFocusable=true;contentDescription="Обозначения карты";setOnClickListener{val open=legend.visibility!=View.VISIBLE;legend.visibility=if(open)View.VISIBLE else View.GONE;text=if(open)"Обозначения  ⌃" else "Обозначения  ⌄"}})
        c.addView(legend);space(c,6)
        c.addView(text("Двумя пальцами — масштаб, одним — перемещение. Светлый пунктир — последующий записанный путь.",10f,muted))
        val state=text("",15f,ink,true);space(c,16);c.addView(state)
        val info=text("",12f,muted);space(c,6);c.addView(info)
        val time=text("",12f,muted);space(c,12);c.addView(time)
        fun update(){val t=ticks.getJSONObject(tickIndex);val currentTime=t.optDouble("t",0.0)
            val mission=(0 until (missions?.length()?:0)).mapNotNull{missions?.optJSONObject(it)}.firstOrNull{it.optString("id")==t.optString("m")}
            missionTitle.text=if(mission==null)"Площадка" else place(mission.optString("from"))+" → "+place(mission.optString("to"))
            state.text=label(t.optString("st"));state.setTextColor(if(t.optString("st") in listOf("lost","estop"))red else if(t.optString("st")=="arrived")green else blue)
            info.text="Скорость "+number(kotlin.math.abs(t.optDouble("v",0.0))*3.6)+" км/ч · "+(if(t.optJSONArray("pe")==null)"Оценка позы недоступна" else "Оценка позы доступна")+(if(t.optString("nt").isNotBlank())"\nСобытие: "+eventDescription(t.optString("nt"))else"")
            time.text=clock(currentTime)+" / "+clock(r.optDouble("duration",0.0));map.index=tickIndex;map.invalidate()
        }
        val seek=SeekBar(this).apply{max=ticks.length()-1;progress=tickIndex;progressTintList=android.content.res.ColorStateList.valueOf(blue);thumbTintList=android.content.res.ColorStateList.valueOf(blue);setOnSeekBarChangeListener(object:SeekBar.OnSeekBarChangeListener{override fun onProgressChanged(s:SeekBar?,v:Int,fromUser:Boolean){tickIndex=v;update()};override fun onStartTrackingTouch(s:SeekBar?){stopReplay()};override fun onStopTrackingTouch(s:SeekBar?){} })}
        c.addView(seek);update();space(c,10)
        lateinit var play:Button
        var speed=10
        play=button("Воспроизвести",android.R.drawable.ic_media_play){
            if(playback!=null){stopReplay()}
            else{
                if(tickIndex>=ticks.length()-1)tickIndex=0
                play.text="Пауза";play.setCompoundDrawables(nativeIcon(android.R.drawable.ic_media_pause,17,Color.WHITE),null,null,null)
                val task=object:Runnable{override fun run(){
                    if(!active||detail!==data){stopReplay();return}
                    tickIndex=minOf(ticks.length()-1,tickIndex+speed);seek.progress=tickIndex
                    if(tickIndex==ticks.length()-1){stopReplay()}
                    else handler.postDelayed(this,100)
                }}
                playback=task;handler.post(task)
            }
        }
        playbackButton=play
        val controls=row();controls.addView(play,LinearLayout.LayoutParams(0,dp(48),1f))
        lateinit var speedButton:Button
        speedButton=button("10×"){speed=when(speed){1->5;5->10;else->1};speedButton.text="${speed}×"}
        controls.addView(speedButton,LinearLayout.LayoutParams(dp(78),dp(48)).apply{marginStart=dp(8)});c.addView(controls)
        if(!r.isNull("test_profile"))c.addView(text("ИНЖЕНЕРНЫЙ ТЕСТ · неофициальная оценка",12f,Color.rgb(190,123,30),true))
        val events=r.optJSONArray("events")
        if(events!=null){
            val journal=card();journal.addView(text("Журнал локализации",16f,ink,true))
            var found=0
            for(i in 0 until events.length()){
                val event=events.getJSONObject(i)
                if(event.optString("type")!="localized")continue
                found++;space(journal,10)
                journal.addView(text("Положение определено · "+clock(event.getDouble("t"))+"\nОценка: "+number(event.getDouble("x"))+", "+number(event.getDouble("y"))+" м",13f,blue).apply{setCompoundDrawables(nativeIcon(android.R.drawable.ic_menu_mylocation,17,blue),null,null,null);compoundDrawablePadding=dp(6)})
                journal.addView(button("Показать флажок"){tickIndex=(0 until ticks.length()).firstOrNull{ticks.getJSONObject(it).getDouble("t")>=event.getDouble("t")}?:0;seek.progress=tickIndex;update()})
            }
            if(found==0)journal.addView(text("Событий определения положения нет",12f,muted))
        }
        c.addView(text("Оценка "+number(r.getJSONObject("score").getDouble("total"))+" / 100",21f,blue,true))
        space(c,10);c.addView(text("Пройдено "+number(r.getDouble("distance"))+" м\nМакс. ошибка позы "+(if(r.isNull("max_pose_error"))"нет оценки" else number(r.getDouble("max_pose_error"))+" м")+"\nМиссий "+r.getJSONArray("trips").length(),12f,muted))
        val blocks=r.getJSONObject("score").getJSONObject("blocks")
        val titles=mapOf("delivery" to "Доставки","efficiency" to "Эффективность","safety" to "Безопасность","rules" to "Правила движения","pose" to "Оценка позы","collisions" to "Столкновения")
        for(key in blocks.keys()){space(c,7);c.addView(text((titles[key]?:key)+"   "+number(blocks.getDouble(key)),12f,muted))}
    }
    private fun acknowledge(ep:JSONObject){
        if(!online){Toast.makeText(this,"Нет связи с сервером",Toast.LENGTH_SHORT).show();return}
        AlertDialog.Builder(this).setTitle("Принять эпизод в работу?").setMessage("Подтверждение будет доступно диспетчеру с вашим кодом сотрудника.").setNegativeButton("Отмена",null).setPositiveButton("Принять"){_,_->
            val ids=ep.getString("id").split(":");val base=server()
            worker.execute{try{request(base,"/api/episodes/"+ids[0]+"/"+ids[1]+"/acknowledge","POST",JSONObject());runOnUiThread{refresh()}}catch(e:Exception){runOnUiThread{failure(e)}}}
        }.show()
    }
    private fun logout(){
        runRequestId++;loadingRunDialog?.dismiss();loadingRunDialog=null
        val base=server();val session=token()
        worker.execute{runCatching{request(base,"/api/auth/logout","POST",JSONObject(),session)}}
        (getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).cancel(714)
        prefs.edit().remove("session").remove("employee_code").apply();showLogin()
    }
    private fun settings(){
        val input=input().apply{setText(server());inputType=InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI}
        AlertDialog.Builder(this).setTitle("Адрес сервера").setView(input).setNegativeButton("Отмена",null).setPositiveButton("Сохранить"){_,_->
            val url=input.text.toString().trim().trimEnd('/')
            if(url.startsWith("https://")&&runCatching{URL(url).host.isNotBlank()}.getOrDefault(false)){
                if(url!=server()){
                    runRequestId++;stopReplay();(getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).cancel(714)
                    prefs.edit().putString("server",url).remove("session").remove("employee_code").apply();online=false;workspaceSnapshot="";showLogin()
                }
            }
            else Toast.makeText(this,"Нужен защищённый адрес https://",Toast.LENGTH_LONG).show()
        }.show()
    }
}

/** Small line icons share the same stroke and proportions across the navigation. */
private class NavigationGlyph(private val kind:Int,private val tint:Int):android.graphics.drawable.Drawable(){
    private val paint=Paint(Paint.ANTI_ALIAS_FLAG).apply{style=Paint.Style.STROKE;strokeWidth=1.7f;strokeCap=Paint.Cap.ROUND;strokeJoin=Paint.Join.ROUND}
    override fun draw(canvas:Canvas){
        canvas.save();canvas.translate(bounds.left.toFloat(),bounds.top.toFloat());canvas.scale(bounds.width()/24f,bounds.height()/24f);paint.color=tint
        when(kind){
            0->{canvas.drawRoundRect(4f,3f,20f,21f,3f,3f,paint);canvas.drawLine(8f,8f,16f,8f,paint);canvas.drawLine(8f,12f,16f,12f,paint);canvas.drawLine(8f,16f,13f,16f,paint)}
            1->{canvas.drawRoundRect(3f,5f,16f,17f,2f,2f,paint);val p=Path();p.moveTo(16f,9f);p.lineTo(20f,9f);p.lineTo(22f,13f);p.lineTo(22f,17f);p.lineTo(16f,17f);canvas.drawPath(p,paint);canvas.drawCircle(7f,18f,2f,paint);canvas.drawCircle(18f,18f,2f,paint)}
            2->{val p=Path();p.moveTo(12f,3f);p.lineTo(22f,20f);p.lineTo(2f,20f);p.close();canvas.drawPath(p,paint);canvas.drawLine(12f,9f,12f,13f,paint);canvas.drawCircle(12f,16.5f,.5f,paint)}
            3->{canvas.drawCircle(5f,6f,2f,paint);canvas.drawCircle(19f,18f,2f,paint);val p=Path();p.moveTo(7f,6f);p.lineTo(15f,6f);p.cubicTo(21f,6f,21f,12f,15f,12f);p.lineTo(9f,12f);p.cubicTo(3f,12f,3f,18f,9f,18f);p.lineTo(17f,18f);canvas.drawPath(p,paint)}
            else->{for(x in listOf(5f,12f,19f))canvas.drawCircle(x,12f,1.5f,paint)}
        }
        canvas.restore()
    }
    override fun setAlpha(alpha:Int){paint.alpha=alpha;invalidateSelf()}
    override fun setColorFilter(filter:ColorFilter?){paint.colorFilter=filter;invalidateSelf()}
    @Deprecated("Deprecated in Java") override fun getOpacity()=PixelFormat.TRANSLUCENT
}

/** Geometry and positions come from the selected JSONL; camera controls never alter data. */
private class RunMap(context:Context,private val header:JSONObject,private val ticks:JSONArray,var index:Int):View(context){
    private val paint=Paint(Paint.ANTI_ALIAS_FLAG)
    private val density=resources.displayMetrics.density
    private val map=header.getJSONObject("map")
    private val bounds=run {
        var minX=Double.POSITIVE_INFINITY;var minY=Double.POSITIVE_INFINITY;var maxX=Double.NEGATIVE_INFINITY;var maxY=Double.NEGATIVE_INFINITY
        fun include(x:Double,y:Double){minX=minOf(minX,x);minY=minOf(minY,y);maxX=maxOf(maxX,x);maxY=maxOf(maxY,y)}
        fun polygon(array:JSONArray){for(i in 0 until array.length()){val p=array.getJSONArray(i);include(p.getDouble(0),p.getDouble(1))}}
        val roads=map.getJSONArray("drivable");for(i in 0 until roads.length())polygon(roads.getJSONArray(i))
        for(key in listOf("buildings","zones")){val items=map.getJSONArray(key);for(i in 0 until items.length())polygon(items.getJSONObject(i).getJSONArray("polygon"))}
        for(i in 0 until ticks.length()){val t=ticks.getJSONObject(i);include(t.getDouble("x"),t.getDouble("y"))}
        if(minX.isFinite())JSONArray(listOf(minX-8,minY-8,maxX+8,maxY+8))else map.getJSONArray("bounds")
    }
    private val accent=Color.rgb(39,116,95)
    private val ink=Color.rgb(32,34,38)
    private val localizationTicks=buildList{
        for(i in 0 until ticks.length())if(ticks.getJSONObject(i).optString("nt").startsWith("LOCALIZATION_ACQUIRED:"))add(i)
    }
    var showZones=true
    var showEstimate=true
    private var zoom=1f
    private var panX=0f
    private var panY=0f
    private var lastX=0f
    private var lastY=0f
    private var scale=1f
    private var offsetX=0f
    private var offsetY=0f
    private val dash=DashPathEffect(floatArrayOf(4*density,4*density),0f)
    private val detector=ScaleGestureDetector(context,object:ScaleGestureDetector.SimpleOnScaleGestureListener(){
        override fun onScale(detector:ScaleGestureDetector):Boolean{zoomBy(detector.scaleFactor,detector.focusX,detector.focusY);return true}
    })
    private val gestures=GestureDetector(context,object:GestureDetector.SimpleOnGestureListener(){
        override fun onDown(e:MotionEvent)=true
        override fun onDoubleTap(e:MotionEvent):Boolean{if(zoom>=3f)resetCamera()else zoomBy(2f,e.x,e.y);return true}
        override fun onSingleTapUp(e:MotionEvent):Boolean{performClick();return true}
    })
    init{detector.isQuickScaleEnabled=false;isFocusable=true;contentDescription="Карта записи прогона. Перемещение одним пальцем, масштаб двумя пальцами. Также доступны кнопки масштаба."}
    fun resetCamera(){zoom=1f;panX=0f;panY=0f;invalidate()}
    fun zoomBy(factor:Float,focusX:Float=width/2f,focusY:Float=height/2f){
        val next=(zoom*factor).coerceIn(1f,6f);val ratio=next/zoom
        panX=(focusX-width/2f)-(focusX-width/2f-panX)*ratio
        panY=(focusY-height/2f)-(focusY-height/2f-panY)*ratio
        zoom=next;clampPan();invalidate()
    }
    private fun clampPan(){panX=panX.coerceIn(-width*(zoom-1)/2,width*(zoom-1)/2);panY=panY.coerceIn(-height*(zoom-1)/2,height*(zoom-1)/2)}
    override fun performClick():Boolean{super.performClick();return true}
    override fun onTouchEvent(event:MotionEvent):Boolean{
        detector.onTouchEvent(event);gestures.onTouchEvent(event)
        when(event.actionMasked){
            MotionEvent.ACTION_DOWN->{parent.requestDisallowInterceptTouchEvent(true);lastX=event.x;lastY=event.y}
            MotionEvent.ACTION_MOVE->{if(!detector.isInProgress&&event.pointerCount==1){panX+=event.x-lastX;panY+=event.y-lastY;clampPan();invalidate()};lastX=event.x;lastY=event.y}
            MotionEvent.ACTION_POINTER_UP->{val remaining=if(event.actionIndex==0)1 else 0;lastX=event.getX(remaining);lastY=event.getY(remaining)}
            MotionEvent.ACTION_UP,MotionEvent.ACTION_CANCEL->parent.requestDisallowInterceptTouchEvent(false)
        }
        return true
    }
    private fun point(x:Double,y:Double)=PointF(offsetX+(x-bounds.getDouble(0)).toFloat()*scale,offsetY-(y-bounds.getDouble(1)).toFloat()*scale)
    private fun polygon(canvas:Canvas,array:JSONArray,color:Int,stroke:Int?=null,dashed:Boolean=false){
        if(array.length()==0)return
        val path=Path()
        for(i in 0 until array.length()){val p=array.getJSONArray(i);val q=point(p.getDouble(0),p.getDouble(1));if(i==0)path.moveTo(q.x,q.y)else path.lineTo(q.x,q.y)}
        path.close();paint.pathEffect=null;paint.color=color;paint.style=Paint.Style.FILL;canvas.drawPath(path,paint)
        if(stroke!=null){paint.color=stroke;paint.style=Paint.Style.STROKE;paint.strokeWidth=density;paint.pathEffect=if(dashed)dash else null;canvas.drawPath(path,paint);paint.pathEffect=null}
    }
    private fun trace(until:Int,estimate:Boolean=false):Path{
        val result=Path();val stride=maxOf(1,ticks.length()/900);var first=true
        fun add(i:Int){val t=ticks.getJSONObject(i);val pe=t.optJSONArray("pe");if(estimate&&pe==null)return;val p=if(estimate)point(pe!!.getDouble(0),pe.getDouble(1))else point(t.getDouble("x"),t.getDouble("y"));if(first){result.moveTo(p.x,p.y);first=false}else result.lineTo(p.x,p.y)}
        for(i in 0..until step stride)add(i)
        if(until%stride!=0)add(until)
        return result
    }
    private fun text(canvas:Canvas,label:String,x:Float,y:Float,size:Float=10f,color:Int=ink,center:Boolean=false,halo:Boolean=false){
        paint.pathEffect=null;paint.textSize=size*density;paint.typeface=Typeface.create("sans-serif-medium",Typeface.NORMAL);paint.textAlign=if(center)Paint.Align.CENTER else Paint.Align.LEFT
        if(halo){paint.style=Paint.Style.STROKE;paint.strokeWidth=3*density;paint.color=Color.rgb(246,248,241);canvas.drawText(label,x,y,paint)}
        paint.style=Paint.Style.FILL;paint.color=color;canvas.drawText(label,x,y,paint)
    }
    override fun onDraw(canvas:Canvas){
        super.onDraw(canvas);if(ticks.length()==0)return
        index=index.coerceIn(0,ticks.length()-1)
        canvas.drawColor(Color.rgb(242,244,238));paint.style=Paint.Style.FILL;paint.color=Color.rgb(210,218,201)
        val grid=20*density;var gx=grid
        while(gx<width){var gy=grid;while(gy<height){canvas.drawCircle(gx,gy,.65f*density,paint);gy+=grid};gx+=grid}
        val worldW=(bounds.getDouble(2)-bounds.getDouble(0)).toFloat();val worldH=(bounds.getDouble(3)-bounds.getDouble(1)).toFloat()
        scale=minOf((width-40*density)/worldW,(height-60*density)/worldH)*zoom
        offsetX=(width-worldW*scale)/2+panX;offsetY=(height+worldH*scale)/2+panY
        paint.strokeCap=Paint.Cap.ROUND;paint.strokeJoin=Paint.Join.ROUND
        val roads=map.getJSONArray("drivable");for(i in 0 until roads.length())polygon(canvas,roads.getJSONArray(i),Color.WHITE,Color.rgb(220,226,212))
        val buildings=map.getJSONArray("buildings");for(i in 0 until buildings.length())polygon(canvas,buildings.getJSONObject(i).getJSONArray("polygon"),Color.rgb(217,223,210),Color.rgb(188,198,178))
        if(showZones){val zones=map.getJSONArray("zones");for(i in 0 until zones.length()){val z=zones.getJSONObject(i);val (fill,stroke)=when(z.getString("type")){"gnss_shadow"->0x33A7C2D3 to Color.rgb(114,150,174);"forbidden"->0x55F3DFDB to Color.rgb(186,127,119);"speed_limit"->0x66F3E9CF to Color.rgb(176,154,97);else->0x33A9C6A5 to Color.rgb(139,171,133)};polygon(canvas,z.getJSONArray("polygon"),fill,stroke,true)}}
        val patches=header.optJSONArray("map_patches");if(patches!=null)for(i in 0 until patches.length()){val patch=patches.getJSONObject(i);polygon(canvas,patch.optJSONArray("polygon")?:JSONArray(),if(patch.optString("op")=="add")Color.rgb(198,173,145)else Color.rgb(242,244,238),Color.rgb(162,138,108),true)}
        val buildingNames=mapOf("W" to "СКЛАД","A" to "ЦЕХ А","B" to "ЦЕХ Б","N1" to "N1","T" to "T","S" to "S")
        for(i in 0 until buildings.length()){val b=buildings.getJSONObject(i);val label=buildingNames[b.optString("id")]?:continue;val poly=b.getJSONArray("polygon");if(poly.length()==0)continue;var x=0.0;var y=0.0;for(k in 0 until poly.length()){x+=poly.getJSONArray(k).getDouble(0);y+=poly.getJSONArray(k).getDouble(1)};val q=point(x/poly.length(),y/poly.length());text(canvas,label,q.x,q.y,9f,Color.rgb(97,112,85),true)}
        paint.style=Paint.Style.STROKE;paint.pathEffect=dash;paint.strokeWidth=1.4f*density;paint.color=Color.rgb(179,197,166);canvas.drawPath(trace(ticks.length()-1),paint);paint.pathEffect=null
        val past=trace(index);paint.strokeWidth=5*density;paint.color=Color.WHITE;canvas.drawPath(past,paint);paint.strokeWidth=2.5f*density;paint.color=accent;canvas.drawPath(past,paint)
        if(showEstimate){paint.strokeWidth=1.3f*density;paint.color=Color.rgb(176,123,56);paint.pathEffect=dash;canvas.drawPath(trace(index,true),paint);paint.pathEffect=null}
        val t=ticks.getJSONObject(index)
        val missions=header.optJSONArray("missions");val destination=(0 until (missions?.length()?:0)).mapNotNull{missions?.optJSONObject(it)}.firstOrNull{it.optString("id")==t.optString("m")}?.optString("to")
        val points=map.optJSONObject("points")?:header.optJSONObject("points")
        if(points!=null)for(key in points.keys()){
            val target=points.optJSONObject(key)?:continue;val q=point(target.getDouble("x"),target.getDouble("y"));val selected=destination==key
            paint.style=Paint.Style.FILL;if(selected){paint.color=0x2227745F;canvas.drawCircle(q.x,q.y,12*density,paint)}
            paint.color=if(selected)accent else Color.WHITE;canvas.drawCircle(q.x,q.y,5*density,paint);paint.style=Paint.Style.STROKE;paint.strokeWidth=1.5f*density;paint.color=accent;canvas.drawCircle(q.x,q.y,5*density,paint)
            val name=mapOf("warehouse" to "Склад","shop_a" to "Цех А","shop_b" to "Цех Б","charger" to "Зарядка")[key]?:key
            text(canvas,name,q.x+9*density,q.y-7*density,9f,Color.rgb(60,83,51),halo=true)
        }
        val p=point(t.getDouble("x"),t.getDouble("y"))
        val sector=t.optJSONObject("sensor_fault")?.optJSONArray("lidar_sector")
        if(sector!=null){paint.style=Paint.Style.FILL;paint.color=0x33BB786B;val fan=Path();fan.moveTo(p.x,p.y);for(deg in sector.getInt(0)..sector.getInt(1) step 3){val angle=t.getDouble("th")+Math.toRadians(deg.toDouble());val edge=point(t.getDouble("x")+20*kotlin.math.cos(angle),t.getDouble("y")+20*kotlin.math.sin(angle));fan.lineTo(edge.x,edge.y)};fan.close();canvas.drawPath(fan,paint)}
        for(i in localizationTicks){if(i>index)break;val pe=ticks.getJSONObject(i).optJSONArray("pe")?:continue;val q=point(pe.getDouble(0),pe.getDouble(1));paint.style=Paint.Style.STROKE;paint.color=Color.rgb(99,137,85);paint.strokeWidth=1.5f*density;canvas.drawLine(q.x,q.y,q.x,q.y-18*density,paint);paint.style=Paint.Style.FILL;val flag=Path();flag.moveTo(q.x,q.y-18*density);flag.lineTo(q.x+10*density,q.y-18*density);flag.lineTo(q.x+7*density,q.y-13*density);flag.lineTo(q.x+10*density,q.y-9*density);flag.lineTo(q.x,q.y-9*density);flag.close();canvas.drawPath(flag,paint)}
        val peds=t.optJSONArray("peds");if(peds!=null)for(i in 0 until peds.length()){val person=peds.getJSONArray(i);val q=point(person.getDouble(0),person.getDouble(1));paint.style=Paint.Style.FILL;paint.color=Color.rgb(179,111,100);canvas.drawCircle(q.x,q.y,3.5f*density,paint);paint.style=Paint.Style.STROKE;paint.strokeWidth=density;paint.color=Color.WHITE;canvas.drawCircle(q.x,q.y,3.5f*density,paint)}
        if(showEstimate){val pose=t.optJSONArray("pe");if(pose!=null){val q=point(pose.getDouble(0),pose.getDouble(1));paint.style=Paint.Style.FILL;paint.color=Color.WHITE;canvas.drawCircle(q.x,q.y,4*density,paint);paint.style=Paint.Style.STROKE;paint.strokeWidth=1.5f*density;paint.color=Color.rgb(176,123,56);canvas.drawCircle(q.x,q.y,4*density,paint)}}
        paint.style=Paint.Style.FILL;paint.color=0x1827745F;canvas.drawCircle(p.x,p.y,16*density,paint)
        paint.style=Paint.Style.STROKE;paint.color=accent;paint.strokeWidth=density;canvas.drawCircle(p.x,p.y,.9f*scale,paint)
        val previous=ticks.getJSONObject(maxOf(0,index-1));val braking=kotlin.math.abs(t.getDouble("v"))<.03||kotlin.math.abs(t.getDouble("v"))<kotlin.math.abs(previous.getDouble("v"))-.015||t.optString("st")=="estop"
        canvas.save();canvas.translate(p.x,p.y);canvas.rotate(Math.toDegrees(-t.getDouble("th")).toFloat());canvas.scale(density,density)
        paint.style=Paint.Style.FILL;paint.color=ink;canvas.drawRoundRect(-10f,-7f,10f,7f,4f,4f,paint);paint.style=Paint.Style.STROKE;paint.strokeWidth=1.5f;paint.color=Color.WHITE;canvas.drawRoundRect(-10f,-7f,10f,7f,4f,4f,paint)
        val nose=Path();nose.moveTo(1f,-3f);nose.lineTo(5f,0f);nose.lineTo(1f,3f);paint.color=Color.rgb(214,233,181);canvas.drawPath(nose,paint);paint.color=if(braking)Color.rgb(218,138,126)else Color.rgb(214,233,181);canvas.drawLine(-6f,-3f,-6f,3f,paint)
        paint.style=Paint.Style.FILL;paint.color=Color.rgb(221,180,117);if(kotlin.math.abs(t.getDouble("w"))>.12)canvas.drawCircle(6f,if(t.getDouble("w")>0)-5f else 5f,1.5f,paint);canvas.restore()
        text(canvas,"N ↑",14*density,22*density,10f,Color.rgb(105,116,97),halo=true)
        text(canvas,"${(zoom*100).toInt()}%",width-44*density,height-14*density,9f,Color.rgb(105,116,97))
    }
}
