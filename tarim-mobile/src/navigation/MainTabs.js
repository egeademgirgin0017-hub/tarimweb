import React from 'react';
import { Text } from 'react-native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import DashboardScreen from '../screens/DashboardScreen';
import FarmsScreen from '../screens/FarmsScreen';
import DevicesScreen from '../screens/DevicesScreen';
import SulamaScreen from '../screens/SulamaScreen';
import ProfileScreen from '../screens/ProfileScreen';
import { colors } from '../constants/theme';

const Tab = createBottomTabNavigator();

const ICONS = {
  Dashboard: '🌱',
  Farms: '🗺️',
  Devices: '📡',
  Sulama: '💧',
  Profile: '👤',
};

export default function MainTabs() {
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerStyle: { backgroundColor: colors.primary },
        headerTintColor: '#fff',
        headerTitleStyle: { fontWeight: '700' },
        tabBarActiveTintColor: colors.accent,
        tabBarInactiveTintColor: 'rgba(255,255,255,0.7)',
        tabBarStyle: { backgroundColor: colors.primaryDark, borderTopColor: colors.primaryDark },
        tabBarIcon: ({ focused }) => (
          <Text style={{ fontSize: focused ? 20 : 16 }}>{ICONS[route.name] || '🌱'}</Text>
        ),
      })}
    >
      <Tab.Screen name="Dashboard" component={DashboardScreen} options={{ title: 'Ana Sayfa' }} />
      <Tab.Screen name="Farms" component={FarmsScreen} options={{ title: 'Tarlar' }} />
      <Tab.Screen name="Devices" component={DevicesScreen} options={{ title: 'Cihazlar' }} />
      <Tab.Screen name="Sulama" component={SulamaScreen} options={{ title: 'Sulama' }} />
      <Tab.Screen name="Profile" component={ProfileScreen} options={{ title: 'Profil' }} />
    </Tab.Navigator>
  );
}