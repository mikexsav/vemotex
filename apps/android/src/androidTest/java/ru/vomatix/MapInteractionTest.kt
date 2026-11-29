package ru.vomatix

import android.graphics.Bitmap
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso.onView
import androidx.test.espresso.action.ViewActions.click
import androidx.test.espresso.action.ViewActions.scrollTo
import androidx.test.espresso.matcher.ViewMatchers.withContentDescription
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File

/** Uses a sampled, saved 01_clear log; no API, live telemetry or original app data. */
@RunWith(AndroidJUnit4::class)
class MapInteractionTest {
    private fun field(target:Any,name:String)=target.javaClass.getDeclaredField(name).apply{isAccessible=true}
    private fun mapIn(view:View):View? {
        if(view.javaClass.simpleName=="RunMap")return view
        if(view is ViewGroup)for(i in 0 until view.childCount)mapIn(view.getChildAt(i))?.let{return it}
        return null
    }
    @Test fun recordedMapSupportsCameraLayersAndNavigation(){
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val fixture=JSONObject(instrumentation.context.assets.open("map-fixture.json").bufferedReader().use{it.readText()})
        ActivityScenario.launch(MainActivity::class.java).use{scenario->
            scenario.onActivity{activity->
                field(activity,"workspaceReady").setBoolean(activity,true)
                field(activity,"active").setBoolean(activity,false)
                field(activity,"runs").set(activity,JSONArray().put(fixture.getJSONObject("run")))
                field(activity,"user").set(activity,JSONObject().put("role","operator").put("name","Проверка UI").put("code","preview"))
                activity.javaClass.getDeclaredMethod("showWorkspace").apply{isAccessible=true}.invoke(activity)
            }
            instrumentation.waitForIdleSync();android.os.SystemClock.sleep(350);saveScreenshot("android-overview.png")
            scenario.onActivity{activity->
                field(activity,"detail").set(activity,fixture.getJSONObject("detail"))
                field(activity,"current").set(activity,fixture.getJSONObject("run"))
                field(activity,"tickIndex").setInt(activity,100)
                activity.javaClass.getDeclaredMethod("render",Boolean::class.javaPrimitiveType).apply{isAccessible=true}.invoke(activity,false)
            }
            onView(withContentDescription("Увеличить карту")).perform(click())
            scenario.onActivity{activity->
                val map=mapIn(activity.findViewById(android.R.id.content))!!
                assertTrue(field(map,"zoom").getFloat(map)>1f)
                val before=field(map,"panX").getFloat(map)
                val now=android.os.SystemClock.uptimeMillis()
                for((action,dx) in listOf(MotionEvent.ACTION_DOWN to 0f,MotionEvent.ACTION_MOVE to 30f,MotionEvent.ACTION_UP to 30f)){
                    MotionEvent.obtain(now,now+dx.toLong()+1,action,map.width/2f+dx,map.height/2f,0).also{map.dispatchTouchEvent(it);it.recycle()}
                }
                assertTrue("Dragging must move the camera",field(map,"panX").getFloat(map)!=before)
            }
            onView(withContentDescription("Сбросить масштаб")).perform(click())
            scenario.onActivity{activity->
                val map=mapIn(activity.findViewById(android.R.id.content))!!
                val now=android.os.SystemClock.uptimeMillis()+500;var sequence=0L;val x=map.width/2f;val y=map.height/2f
                fun touch(action:Int,spread:Float,count:Int){
                    val properties=Array(count){i->MotionEvent.PointerProperties().apply{id=i;toolType=MotionEvent.TOOL_TYPE_FINGER}}
                    val coords=Array(count){i->MotionEvent.PointerCoords().apply{this.x=x+(if(i==0)-spread else spread);this.y=y;pressure=1f;size=1f}}
                    MotionEvent.obtain(now,now+(++sequence)*50,action,count,properties,coords,0,0,1f,1f,0,0,android.view.InputDevice.SOURCE_TOUCHSCREEN,0).also{map.dispatchTouchEvent(it);it.recycle()}
                }
                touch(MotionEvent.ACTION_DOWN,80f,1)
                touch(MotionEvent.ACTION_POINTER_DOWN or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT),80f,2)
                touch(MotionEvent.ACTION_MOVE,150f,2);touch(MotionEvent.ACTION_MOVE,230f,2);touch(MotionEvent.ACTION_MOVE,300f,2);touch(MotionEvent.ACTION_MOVE,360f,2)
                touch(MotionEvent.ACTION_POINTER_UP or (1 shl MotionEvent.ACTION_POINTER_INDEX_SHIFT),230f,2)
                touch(MotionEvent.ACTION_UP,230f,1)
                assertTrue("Pinch must enlarge the camera",field(map,"zoom").getFloat(map)>1.05f)
            }
            onView(withContentDescription("Сбросить масштаб")).perform(click())
            onView(withContentDescription("Показать или скрыть зоны")).perform(click())
            onView(withContentDescription("Показать или скрыть оценку положения")).perform(click())
            scenario.onActivity{activity->
                val map=mapIn(activity.findViewById(android.R.id.content))!!
                assertEquals(1f,field(map,"zoom").getFloat(map),0f)
                assertEquals(0f,field(map,"panX").getFloat(map),0f)
                assertFalse(field(map,"showZones").getBoolean(map))
                assertFalse(field(map,"showEstimate").getBoolean(map))
            }
            onView(withContentDescription("Показать или скрыть зоны")).perform(click())
            onView(withContentDescription("Показать или скрыть оценку положения")).perform(click())
            onView(withContentDescription("Обозначения карты")).perform(scrollTo(),click())
            onView(withContentDescription("Обозначения карты")).perform(scrollTo(),click())
            scenario.onActivity{activity->(field(activity,"content").get(activity) as View).parent.let{(it as android.widget.ScrollView).scrollTo(0,0)}}
            android.os.SystemClock.sleep(350);saveScreenshot("android-map.png")
            onView(withContentDescription("Рейсы")).perform(click())
            scenario.onActivity{assertEquals(1,field(it,"section").getInt(it));assertNull(field(it,"detail").get(it))}
        }
    }
    private fun saveScreenshot(name:String){
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val image=instrumentation.uiAutomation.takeScreenshot()
        File(instrumentation.targetContext.filesDir,name).outputStream().use{image.compress(Bitmap.CompressFormat.PNG,100,it)}
        image.recycle()
    }
}
